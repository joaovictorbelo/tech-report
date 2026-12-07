"""Pontos de entrada do tech-report.

Comandos:
  collect           coleta os feeds de sources.yaml e grava os candidatos em JSON
  rank              escolhe com um LLM os melhores candidatos de cada eixo
  write             escreve cada item em PT-BR e envia pelos canais do config (e-mail, Telegram)
  test-email        envia um e-mail de exemplo (sem LLM, sem custo) para testar SMTP e layout
  preview           gera out/email.html a partir de out/written.json, sem enviar nada
  check-sources     testa cada feed de sources.yaml e mostra quais respondem
  hello             envia a mensagem de teste (passo 1 do plano)
  alert             avisa pelos canais do config que o workflow falhou
  discover-chat-id  descobre o chat_id e o envia ao próprio bot
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import article, collector, costs, email_template, history, lesson, mailer, messages, ranker, site, skills, telegram, writer
from .config import ConfigError, load_config
from .llm import AnthropicLLM, LLMError, Usage
from .skills import SkillsError
from .sources import SourcesError, load_sources


def _env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"Variável de ambiente ausente: {name}")
    return value


def _send(text: str, parse_mode: str | None = None) -> None:
    telegram.send_message(_env("TELEGRAM_BOT_TOKEN"), _env("TELEGRAM_CHAT_ID"), text, parse_mode)


def _send_greeting(image: str, caption: str) -> None:
    """Envia a imagem do bot com a legenda; se a imagem falhar, manda só o texto."""
    path = Path(__file__).resolve().parents[2] / image
    try:
        telegram.send_photo(_env("TELEGRAM_BOT_TOKEN"), _env("TELEGRAM_CHAT_ID"), path, caption, "HTML")
    except (telegram.TelegramError, OSError) as error:
        print(f"AVISO imagem de bom dia não enviada ({error}); enviando só o texto")
        _send(caption, "HTML")


def hello(args: argparse.Namespace) -> int:
    _send("Tech Report: o esqueleto está no ar. Esta é a mensagem de teste das 7h.")
    return 0


def _channels_for_alert() -> tuple[str, ...]:
    try:
        return load_config("config.yaml").channels
    except (ConfigError, OSError):  # o alerta não pode depender de um config.yaml válido
        return ("email", "telegram")


def _run_channels(channels: tuple[str, ...], senders: dict) -> int:
    """Roda cada canal; um canal com falha não impede os outros. Falha só se nenhum entregou."""
    delivered = 0
    for channel in channels:
        try:
            senders[channel]()
            delivered += 1
        except (telegram.TelegramError, mailer.MailError, OSError, SystemExit) as error:
            print(f"AVISO canal {channel} falhou: {error}")
    return delivered


STEP_NAMES = {"OUTCOME_COLLECT": "coleta", "OUTCOME_RANK": "ranking", "OUTCOME_WRITE": "escrita e envio"}


def _run_link() -> str:
    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    return f"{server}/{repo}/actions/runs/{run_id}"


def _failed_steps(env: dict | None = None) -> list[str]:
    env = os.environ if env is None else env
    return [name for key, name in STEP_NAMES.items() if env.get(key) == "failure"]


def _send_alert(subject: str, text: str) -> int:
    """Manda o alerta pelos canais configurados; falha só se nenhum entregou."""

    def by_email() -> None:
        settings = mailer.settings_from_env()
        mailer.send(mailer.build_message(settings, subject, text), settings)

    return _run_channels(_channels_for_alert(), {"email": by_email, "telegram": lambda: _send(text)})


def alert(args: argparse.Namespace) -> int:
    if args.text:
        subject, text = args.subject or "Tech Report: aviso", args.text
    else:
        failed = _failed_steps()
        where = f" na etapa: {', '.join(failed)}" if failed else ""
        subject = "Tech Report: a rotina de hoje falhou"
        text = f"Tech Report: a rotina de hoje falhou{where}.\n{_run_link()}"
    return 0 if _send_alert(subject, text) else 1


def _record_cost(config, path: str, now: datetime, brl: float) -> None:
    """Soma o custo da execução em costs.json e avisa se passar dos limites. Nunca derruba a rotina."""
    try:
        day = history.today(now)
        data = costs.record(costs.load(path), day, brl)
        costs.save(path, data, day)
        found = costs.warnings(data, day, config.daily_alert_brl, config.monthly_cap_brl)
        print(f"Custo de hoje R$ {costs.day_total(data, day):.3f}; mês R$ {costs.month_total(data, day):.2f}")
        if found:
            _send_alert("Tech Report: alerta de custo", "\n".join(found) + f"\n{_run_link()}")
    except (OSError, ValueError) as error:
        print(f"AVISO log de custo falhou: {error}")


def discover_chat_id(args: argparse.Namespace) -> int:
    token = _env("TELEGRAM_BOT_TOKEN")
    chat_id = telegram.latest_chat_id(telegram.call(token, "getUpdates"))
    if chat_id is None:
        print("Nenhuma mensagem encontrada. Envie uma mensagem ao bot e rode de novo.")
        return 1
    # O repositório é público: esconde o valor dos logs e entrega só no Telegram.
    print(f"::add-mask::{chat_id}")
    telegram.send_message(
        token,
        chat_id,
        f"Seu chat_id é {chat_id}. Cadastre-o como secret TELEGRAM_CHAT_ID no repositório.",
    )
    print("chat_id enviado ao bot, confira no Telegram.")
    return 0


def _drop_already_sent(path: Path, history_path: str, now: datetime) -> int:
    """Remove dos candidatos gravados os links que o histórico mostra como já enviados."""
    if not Path(history_path).exists():
        return 0
    data = json.loads(path.read_text(encoding="utf-8"))
    kept, removed = history.filter_candidates(data["items"], history.seen_urls(history.load(history_path), now))
    if removed:
        data["items"] = kept
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return removed


def collect(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    hours = args.hours or config.window_hours
    per_source = args.per_source or config.per_source
    sources = load_sources(args.sources)
    now = datetime.now(timezone.utc)
    result = collector.collect(sources, now=now, hours=hours, per_source=per_source)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(collector.to_json(result, now, hours), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    counts = " · ".join(f"{axis}: {len(items)}" for axis, items in result.items.items())
    print(f"{result.total} candidatos de {result.read} itens lidos ({counts}). Saída: {out}")
    repeated = _drop_already_sent(out, args.history, now)
    if repeated:
        print(f"{repeated} candidatos já enviados nos últimos {history.DEDUPE_DAYS} dias foram removidos.")
    for name, message in result.errors:
        print(f"ERRO {name}: {message}")
    if args.notify:
        lines = [f"Tech Report: {result.total} candidatos nas últimas {hours}h.", counts]
        if result.errors:
            names = ", ".join(name for name, _ in result.errors)
            lines.append(f"Feeds com erro ({len(result.errors)}): {names}")
        _send("\n".join(lines))
    # Só falha a rotina se nenhum feed respondeu; um feed fora do ar não derruba o resto.
    return 1 if sources and len(result.errors) == len(sources) else 0


def rank(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    candidates = json.loads(Path(args.candidates).read_text(encoding="utf-8"))["items"]
    result = ranker.rank_all(AnthropicLLM(), config, candidates)
    usd, brl = ranker.cost(result.usage, config.ranking_model, config)
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": config.ranking_model,
        "items": result.items,
        "cost": {
            "input_tokens": result.usage.input_tokens,
            "output_tokens": result.usage.output_tokens,
            "usd": round(usd, 6),
            "brl": round(brl, 4),
        },
        "warnings": result.warnings,
    }
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    counts = " · ".join(f"{axis}: {len(items)}" for axis, items in result.items.items())
    print(f"{result.total} itens escolhidos ({counts}). Custo: US$ {usd:.4f} (R$ {brl:.3f}). Saída: {path}")
    for warning in result.warnings:
        print(f"AVISO {warning}")
    return 0


def _notify_telegram(config, items_by_axis: dict[str, list[dict]], now: datetime, skill: dict | None = None) -> None:
    counts = {axis: len(items) for axis, items in items_by_axis.items()}
    _send_greeting(config.greeting_image, messages.greeting_caption(now, counts))
    for axis, items in items_by_axis.items():
        if items:
            for text in messages.axis_messages(axis, items, now):
                _send(text, "HTML")
    if skill:
        _send(messages.skill_message(skill), "HTML")


def _notify_email(
    config,
    items_by_axis: dict[str, list[dict]],
    now: datetime,
    cost_brl: float | None,
    skill: dict | None = None,
    page_url: str | None = None,
) -> None:
    settings = mailer.settings_from_env()
    rendered = email_template.render(items_by_axis, now, cost_brl, skill, page_url)
    image = Path(__file__).resolve().parents[2] / config.greeting_image
    message = mailer.build_message(settings, rendered.subject, rendered.text, rendered.html, (email_template.MASCOT_CID, image))
    mailer.send(message, settings)
    print(f"E-mail enviado: {rendered.subject}")


def _notify(
    config,
    items_by_axis: dict[str, list[dict]],
    cost_brl: float | None = None,
    skill: dict | None = None,
    page_url: str | None = None,
) -> int:
    """Entrega pelos canais do config. Devolve quantos canais entregaram."""
    now = datetime.now(timezone.utc)
    return _run_channels(
        config.channels,
        {
            "email": lambda: _notify_email(config, items_by_axis, now, cost_brl, skill, page_url),
            "telegram": lambda: _notify_telegram(config, items_by_axis, now, skill),
        },
    )


SAMPLE_ITEMS = {
    "ia": [
        {
            "title": "Exemplo: novo modelo reduz custo de inferência", "url": "https://example.com/a", "source": "Fonte de exemplo",
            "published": None, "what": "Texto de exemplo do que aconteceu, em duas ou três frases.", "why": "Texto de exemplo de por que importa.",
        }
    ]
}
IMAGE_URL = "https://raw.githubusercontent.com/{repo}/main/{image}"


def test_email(args: argparse.Namespace) -> int:
    """Envia um e-mail de exemplo com a imagem de duas formas (anexo inline e URL) para diagnóstico."""
    config = load_config(args.config)
    settings = mailer.settings_from_env()
    rendered = email_template.render(SAMPLE_ITEMS, datetime.now(timezone.utc))
    url = IMAGE_URL.format(repo=os.environ.get("GITHUB_REPOSITORY", "joaovictorbelo/tech-report"), image=config.greeting_image)
    extra = (
        '<p style="font-family:sans-serif;font-size:13px;">Teste de imagem. Acima, no cabeçalho: anexo inline (cid). '
        f'Abaixo: a mesma imagem por URL.</p><p><img src="{url}" width="56" height="56" alt="imagem por URL"></p>'
    )
    html = rendered.html.replace("</body>", extra + "</body>")
    image = Path(__file__).resolve().parents[2] / config.greeting_image
    message = mailer.build_message(
        settings, "Tech Report · e-mail de teste", rendered.text, html, (email_template.MASCOT_CID, image)
    )
    mailer.send(message, settings)
    print("E-mail de teste enviado.")
    return 0


def preview(args: argparse.Namespace) -> int:
    written = json.loads(Path(args.written).read_text(encoding="utf-8"))
    rendered = email_template.render(
        written["items"], datetime.now(timezone.utc), written.get("cost", {}).get("total_brl"), written.get("skill")
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    html = rendered.html.replace("cid:" + email_template.MASCOT_CID, args.image)
    out.write_text(html, encoding="utf-8")
    out.with_suffix(".txt").write_text(rendered.text, encoding="utf-8")
    print(f"{rendered.subject}\nSaída: {out} e {out.with_suffix('.txt')}")
    return 0


def _skill_of_the_day(llm, config, skills_path: str, past: dict, now: datetime) -> tuple[dict | None, Usage, list[str]]:
    """Escolhe e escreve a habilidade do dia. Qualquer falha vira aviso: o resumo sai mesmo sem ela."""
    try:
        skill = skills.pick(skills.load_skills(skills_path), past["skills"], history.today(now))
        urls = [link.url for link in skill.links]
        checked = article.fetch_articles(urls, max_chars=200) if urls else []
        links = [
            {"title": link.title, "url": link.url} for link, content in zip(skill.links, checked) if content is not None
        ]
        dropped = len(urls) - len(links)
        data, usage = lesson.write_lesson(llm, config, skill)
    except (SkillsError, LLMError, OSError) as error:
        return None, Usage(), [f"habilidade do dia indisponível: {error}"]
    warnings = [f"habilidade {skill.id}: {dropped} link(s) removido(s), não existem mais"] if dropped else []
    return {"id": skill.id, "area": skill.area, "name": skill.name, "level": skill.level, "links": links, **data}, usage, warnings


def write(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    ranked = json.loads(Path(args.ranked).read_text(encoding="utf-8"))
    flat = [(axis, item) for axis, items in ranked["items"].items() for item in items]
    contents = article.fetch_articles([item["url"] for _, item in flat], max_chars=config.content_chars)
    kept = {axis: [] for axis in ranked["items"]}
    warnings = []
    for (axis, item), content in zip(flat, contents):
        if content is None:
            warnings.append(f"{axis}: link removido, não existe mais: {item['source']}")
            continue
        kept[axis].append({**item, "content": content})
    llm = AnthropicLLM()
    result = writer.write_all(llm, config, kept)
    now = datetime.now(timezone.utc)
    past = history.load(args.history)
    skill, skill_usage, skill_warnings = _skill_of_the_day(llm, config, args.skills, past, now)
    usage = result.usage + skill_usage
    usd, brl = ranker.cost(usage, config.writing_model, config)
    ranking_cost = ranked.get("cost", {})
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": config.writing_model,
        "items": result.items,
        "skill": skill,
        "cost": {
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "usd": round(usd, 6),
            "brl": round(brl, 4),
            "ranking_brl": ranking_cost.get("brl", 0),
            "total_brl": round(brl + ranking_cost.get("brl", 0), 4),
        },
        "warnings": ranked.get("warnings", []) + warnings + result.warnings + skill_warnings,
    }
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    with_text = sum(1 for items in result.items.values() for item in items if item.get("what"))
    print(
        f"{result.total} itens escritos ({with_text} com texto do modelo). "
        f"Custo: escrita R$ {brl:.3f} + ranking R$ {ranking_cost.get('brl', 0):.3f} = R$ {out['cost']['total_brl']:.3f}. "
        f"Saída: {path}"
    )
    print(f"Habilidade do dia: {skill['name']}" if skill else "Habilidade do dia: nenhuma")
    for warning in warnings + result.warnings + skill_warnings:
        print(f"AVISO {warning}")
    if args.costs:
        _record_cost(config, args.costs, now, out["cost"]["total_brl"])
    page_url = None
    if args.site:
        try:
            edition = site.public_edition(out, now)
            pages = site.build_site(args.docs, edition, config.site_keep_days)
            page_url = site.edition_url(config.site_url, edition["date"])
            print(f"Site atualizado: {len(pages)} páginas em {args.docs}/ ({page_url})")
        except OSError as error:
            print(f"AVISO site não gerado, o e-mail leva a edição completa: {error}")
    if args.notify:
        if not _notify(config, result.items, out["cost"]["total_brl"], skill, page_url):
            print("Erro: nenhum canal entregou o resumo")
            return 1
        urls = [item["url"] for items in result.items.values() for item in items]
        history.save(args.history, history.record(past, now, urls, skill["id"] if skill else None), now)
        print(f"Histórico atualizado: {args.history}")
    return 0


def build_site_command(args: argparse.Namespace) -> int:
    """Reconstrói o site a partir de docs/data/ (e, com --written, inclui a edição desse arquivo)."""
    config = load_config(args.config)
    edition = None
    if args.written:
        written = json.loads(Path(args.written).read_text(encoding="utf-8"))
        edition = site.public_edition(written, datetime.now(timezone.utc))
    pages = site.build_site(args.docs, edition, config.site_keep_days)
    print(f"Site: {len(pages)} páginas em {args.docs}/")
    return 0


def already_sent(args: argparse.Namespace) -> int:
    """Diz se a edição de hoje (data de Brasília) já foi enviada. Escreve `sent=true|false` em $GITHUB_OUTPUT.

    Serve para o segundo cron do dia: se o primeiro já entregou, o segundo não gasta nada.
    """
    data = history.load(args.history)
    day = history.today(datetime.now(timezone.utc))
    sent = any(entry["date"] == day for entry in data["items"]) or any(entry["date"] == day for entry in data["skills"])
    print(f"Edição de {day}: {'já enviada' if sent else 'ainda não enviada'}.")
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"sent={'true' if sent else 'false'}\n")
    return 0


def check_sources(args: argparse.Namespace) -> int:
    statuses = collector.check_sources(load_sources(args.sources, only_active=False))
    ok = [s for s in statuses if not s.error]
    rows = ["| Fonte | Eixo | Resultado |", "| --- | --- | --- |"]
    for status in statuses:
        if status.error:
            detail = f"ERRO: {status.error}"
        elif status.newest:
            newest = status.newest.strftime("%Y-%m-%d %H:%M UTC")
            detail = f"ok, {status.entries} itens ({status.dated} com data), mais recente {newest}"
        else:
            detail = f"ok, {status.entries} itens, nenhum com data"
        print(f"{'ERRO' if status.error else 'OK  '} {status.source.name}: {detail}")
        rows.append(f"| {status.source.name} | {status.source.axis} | {detail} |")
    print(f"\n{len(ok)} de {len(statuses)} feeds responderam.")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(f"### {len(ok)} de {len(statuses)} feeds responderam\n\n")
            handle.write("\n".join(rows) + "\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tech_report", description=__doc__)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("hello").set_defaults(run=hello)
    alert_parser = commands.add_parser("alert")
    alert_parser.add_argument("--subject", default=None)
    alert_parser.add_argument("--text", default=None, help="mensagem própria; sem ela, avisa que a rotina falhou e em qual etapa")
    alert_parser.set_defaults(run=alert)
    commands.add_parser("discover-chat-id").set_defaults(run=discover_chat_id)

    collect_parser = commands.add_parser("collect")
    collect_parser.add_argument("--sources", default="sources.yaml")
    collect_parser.add_argument("--config", default="config.yaml")
    collect_parser.add_argument("--out", default="out/candidates.json")
    collect_parser.add_argument("--hours", type=int, default=None, help="padrão: collect.window_hours")
    collect_parser.add_argument("--per-source", type=int, default=None, help="padrão: collect.per_source")
    collect_parser.add_argument("--notify", action="store_true", help="resume a coleta no Telegram")
    collect_parser.add_argument("--history", default="history.json")
    collect_parser.set_defaults(run=collect)

    rank_parser = commands.add_parser("rank")
    rank_parser.add_argument("--config", default="config.yaml")
    rank_parser.add_argument("--candidates", default="out/candidates.json")
    rank_parser.add_argument("--out", default="out/ranked.json")
    rank_parser.set_defaults(run=rank)

    write_parser = commands.add_parser("write")
    write_parser.add_argument("--config", default="config.yaml")
    write_parser.add_argument("--ranked", default="out/ranked.json")
    write_parser.add_argument("--out", default="out/written.json")
    write_parser.add_argument("--skills", default="skills.yaml")
    write_parser.add_argument("--history", default="history.json")
    write_parser.add_argument("--docs", default="docs")
    write_parser.add_argument("--costs", default=None, help="soma o custo da execução neste arquivo (ex.: costs.json) e alerta se passar dos limites")
    write_parser.add_argument("--site", action="store_true", help="gera a página da edição em docs/ e põe o link no e-mail")
    write_parser.add_argument("--notify", action="store_true", help="envia o resumo pelos canais de delivery.channels")
    write_parser.set_defaults(run=write)

    test_parser = commands.add_parser("test-email")
    test_parser.add_argument("--config", default="config.yaml")
    test_parser.set_defaults(run=test_email)

    preview_parser = commands.add_parser("preview")
    preview_parser.add_argument("--written", default="out/written.json")
    preview_parser.add_argument("--out", default="out/email.html")
    preview_parser.add_argument("--image", default="../docs/assets/mascot-pfp.png", help="caminho da imagem na prévia")
    preview_parser.set_defaults(run=preview)

    site_parser = commands.add_parser("site")
    site_parser.add_argument("--config", default="config.yaml")
    site_parser.add_argument("--docs", default="docs")
    site_parser.add_argument("--written", default=None, help="inclui a edição de um written.json, como out/written.json")
    site_parser.set_defaults(run=build_site_command)

    sent_parser = commands.add_parser("already-sent")
    sent_parser.add_argument("--history", default="history.json")
    sent_parser.set_defaults(run=already_sent)

    check_parser = commands.add_parser("check-sources")
    check_parser.add_argument("--sources", default="sources.yaml")
    check_parser.set_defaults(run=check_sources)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(sys.argv[1:] if argv is None else argv)
    run = getattr(args, "run", hello)
    try:
        return run(args)
    except SourcesError as error:
        print(f"Erro em sources.yaml: {error}")
        return 2
    except ConfigError as error:
        print(f"Erro em config.yaml: {error}")
        return 2
    except (telegram.TelegramError, mailer.MailError, LLMError) as error:
        print(f"Erro: {error}")
        return 1
