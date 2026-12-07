"""Gerador do site estático (GitHub Pages, pasta docs/). Funções puras de renderização + gravação em disco, sem rede.

Cada edição vira `docs/data/AAAA-MM-DD.json` (só campos públicos, sem texto de artigo e sem custo) e
`docs/edicoes/AAAA-MM-DD.html`. `docs/index.html` é a edição mais recente; `docs/arquivo.html` lista as datas.
"""

import html
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from .messages import BRT, MONTHS, WEEKDAYS

AXIS_NAMES = {
    "ia": "IA aplicada",
    "dados": "Dados e ML",
    "dev": "Desenvolvimento",
    "design": "Design",
    "carreira": "Carreira e mercado",
}
NAV_NAMES = {"ia": "IA", "dados": "Dados", "dev": "Dev", "design": "Design", "carreira": "Carreira"}
AREA_NAMES = NAV_NAMES
MONTHS_SHORT = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
ITEM_FIELDS = ("title", "url", "source", "published", "what", "why", "reason")
SKILL_FIELDS = ("id", "area", "name", "level", "links", "what", "why", "steps", "check")
KEEP_DAYS = 30
WORDS_PER_MINUTE = 200
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

ICON_COPY = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h8"/></svg>'
ICON_OUT = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 17 17 7M8 7h9v9"/></svg>'
ICON_SAVE = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h12v18l-6-4-6 4z"/></svg>'
ICON_THEME = (
    '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 3v18"/>'
    '<path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor"/></svg>'
)

THEME_BOOT = (
    "<script>try{var t=localStorage.getItem('tr-theme');"
    "if(t==='light'||t==='dark')document.documentElement.setAttribute('data-theme',t)}catch(e){}</script>"
)


def edition_id(now: datetime) -> str:
    return now.astimezone(BRT).date().isoformat()


def _esc(text: object) -> str:
    return html.escape(str(text), quote=True)


def _safe_url(url: object) -> str:
    """Só http(s) vira link; qualquer outra coisa vira '#', porque o texto vem de fontes externas."""
    text = str(url)
    return text if re.match(r"^https?://", text, re.IGNORECASE) else "#"


def public_edition(written: dict, now: datetime) -> dict:
    """Extrai de written.json só o que vai a público: sem texto de artigo, sem custos, sem avisos."""
    items = {
        axis: [{key: item[key] for key in ITEM_FIELDS if item.get(key)} for item in axis_items]
        for axis, axis_items in written.get("items", {}).items()
    }
    skill = written.get("skill")
    return {
        "date": edition_id(now),
        "generated_at": now.isoformat(),
        "items": {axis: kept for axis, kept in items.items() if kept},
        "skill": {key: skill[key] for key in SKILL_FIELDS if key in skill} if skill else None,
    }


def item_id(url: str) -> str:
    import hashlib

    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]


def _words(*texts: str) -> int:
    return sum(len(text.split()) for text in texts if text)


def reading_minutes(edition: dict) -> int:
    total = 0
    for items in edition["items"].values():
        for item in items:
            total += _words(item["title"], item.get("what", ""), item.get("why", ""), item.get("reason", ""))
    skill = edition.get("skill")
    if skill:
        total += _words(skill["name"], skill.get("what", ""), skill.get("why", ""), skill.get("check", ""), *skill.get("steps", []))
    return max(1, round(total / WORDS_PER_MINUTE))


def _date_of(edition: dict) -> date:
    return date.fromisoformat(edition["date"])


def _long_date(day: date) -> str:
    return f"{day.day} de {MONTHS[day.month - 1]}"


def _item_date(published: str | None) -> str:
    if not published:
        return ""
    try:
        local = datetime.fromisoformat(published).astimezone(BRT)
    except ValueError:
        return ""
    return f"{local.day} {MONTHS_SHORT[local.month - 1]}"


def _item_html(item: dict, axis: str, edition_date: str) -> str:
    url = _esc(_safe_url(item["url"]))
    what, why = item.get("what", ""), item.get("why", "")
    if not what and not why:
        why = item.get("reason", "")
    meta = " · ".join(part for part in (item.get("source", ""), _item_date(item.get("published"))) if part)
    iid = item_id(item["url"])
    parts = [
        f'<h3><a href="{url}" rel="noopener noreferrer" target="_blank">{_esc(item["title"])}</a></h3>',
        f'<div class="meta">{_esc(meta)}</div>',
    ]
    if what:
        parts.append(f"<p>{_esc(what)}</p>")
    if why:
        parts.append(f'<div class="why"><strong>Por que importa:</strong>{_esc(why)}</div>')
    parts.append(
        f'<div class="act"><a class="main" href="{url}" rel="noopener noreferrer" target="_blank">Ler original {ICON_OUT}</a>'
        f'<button type="button" class="save" data-save aria-pressed="false">{ICON_SAVE}<span>Tenho interesse</span></button>'
        f'<button type="button" data-copy="{url}" aria-label="Copiar link">{ICON_COPY}<span>Copiar link</span></button></div>'
    )
    snapshot = (
        f' data-url="{url}" data-title="{_esc(item["title"])}" data-source="{_esc(item.get("source", ""))}"'
        f' data-what="{_esc((what or why)[:300])}" data-axis="{_esc(axis)}" data-edition="{_esc(edition_date)}"'
    )
    return (
        f'<article class="it" id="i-{iid}" data-id="{iid}"{snapshot}>'
        f'<button type="button" class="rd" aria-pressed="false" aria-label="Marcar como lido"><span></span></button>'
        f"<div>{''.join(parts)}</div></article>"
    )


def _axis_html(axis: str, items: list[dict], edition_date: str) -> str:
    noun = "item" if len(items) == 1 else "itens"
    return (
        f'<section id="{axis}" aria-labelledby="h-{axis}"><div class="sec"><h2 id="h-{axis}"><span class="mark"></span>'
        f"{_esc(AXIS_NAMES[axis])}<small>{len(items)} {noun}</small></h2></div>"
        + "".join(_item_html(item, axis, edition_date) for item in items)
        + "</section>"
    )


def _skill_html(skill: dict, prefix: str) -> str:
    steps = "".join(f"<li>{_esc(step)}</li>" for step in skill.get("steps", []))
    parts = [
        f'<span class="tag">{_esc(AREA_NAMES.get(skill["area"], skill["area"]))} · {_esc(skill["level"])}</span>',
        f'<h2 id="h-habilidade">{_esc(skill["name"])}</h2>',
        f"<p>{_esc(skill['what'])}</p>" if skill.get("what") else "",
        f"<p>{_esc(skill['why'])}</p>" if skill.get("why") else "",
        f"<h3>Pratique em 15 a 25 min</h3><ol>{steps}</ol>" if steps else "",
        f"<h3>Teste-se</h3><p>{_esc(skill['check'])}</p>" if skill.get("check") else "",
    ]
    links = skill.get("links") or []
    if links:
        items = "".join(
            f'<li><a href="{_esc(_safe_url(link["url"]))}" rel="noopener noreferrer" target="_blank">{_esc(link["title"])}</a></li>'
            for link in links
        )
        parts.append(f"<h3>Para aprofundar</h3><ul>{items}</ul>")
    parts.append(
        f'<button type="button" class="done-btn" data-id="{_esc(skill["id"])}" aria-pressed="false">Marcar como feita</button>'
    )
    return (
        f'<section id="habilidade" class="skill" aria-labelledby="h-habilidade"><div class="bot" role="img" '
        f'aria-label="Robô lendo"></div><div>{"".join(parts)}</div></section>'
    )


def _head(title: str, description: str, prefix: str) -> str:
    return (
        '<!DOCTYPE html>\n<html lang="pt-BR"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="color-scheme" content="light dark">'
        '<meta name="robots" content="noindex,nofollow">'
        f"<title>{_esc(title)}</title><meta name=\"description\" content=\"{_esc(description)}\">"
        f'<link rel="icon" href="{prefix}assets/mascot-pfp.png">'
        f'<link rel="preload" href="{prefix}assets/fonts/bricolage-grotesque.woff2" as="font" type="font/woff2" crossorigin>'
        f'<link rel="preload" href="{prefix}assets/fonts/literata.woff2" as="font" type="font/woff2" crossorigin>'
        f'<link rel="stylesheet" href="{prefix}assets/site.css">{THEME_BOOT}</head>'
    )


def _screen(h1: str, line: str, extra: str = "", prefix: str = "", saved_link: bool = True) -> str:
    link = (
        f'<a class="saved-link" href="{prefix}salvos.html" aria-label="Para ler depois">{ICON_SAVE}'
        '<span data-saved-count></span></a>'
        if saved_link
        else ""
    )
    return (
        f'<header class="screen"><div class="bot" role="img" aria-label="Robô do Tech Report"></div>'
        f"<h1>{_esc(h1)}</h1><p>{_esc(line)}</p>"
        f'<div class="screen-foot">{extra}{link}'
        f'<button type="button" class="theme" aria-label="Trocar tema">{ICON_THEME}</button></div></header>'
    )


def _footer(prefix: str, prev_page: str | None, next_page: str | None, archive_href: str) -> str:
    links = []
    if prev_page:
        links.append(f'<a href="{prev_page}" rel="prev">Edição anterior</a>')
    links.append(f'<a href="{archive_href}">Todas as edições</a>')
    links.append(f'<a href="{prefix}salvos.html">Para ler depois</a>')
    if next_page:
        links.append(f'<a href="{next_page}" rel="next">Próxima edição</a>')
    return (
        f'<footer class="foot"><img class="pose" src="{prefix}assets/mascot/sleeping.png" width="64" height="63" alt="Robô dormindo">'
        f"<p>Até amanhã, 7h.</p><nav aria-label=\"Edições\">{''.join(links)}</nav>"
        "<small>Resumo automático. Os textos são gerados por IA a partir dos artigos originais; confira os links.</small></footer>"
    )


def render_edition(
    edition: dict, prefix: str, prev_page: str | None = None, next_page: str | None = None, archive_href: str = "arquivo.html"
) -> str:
    """Página de uma edição. `prefix` é o caminho até docs/ ('' na raiz, '../' em edicoes/)."""
    day = _date_of(edition)
    weekday = WEEKDAYS[day.weekday()]
    total = sum(len(items) for items in edition["items"].values())
    minutes = reading_minutes(edition)
    noun = "item" if total == 1 else "itens"
    skill = edition.get("skill")
    title = f"Tech Report · {weekday.capitalize()}, {_long_date(day)}"
    if total:
        line = f"{_long_date(day)} · {total} {noun} · cerca de {minutes} min"
    else:
        line = f"{_long_date(day)} · sem novidades que valham a leitura"
    chip = (
        f'<a class="chip" href="#habilidade"><i></i>Habilidade de hoje: {_esc(skill["name"])}</a>' if skill else ""
    )
    nav = [(axis, NAV_NAMES[axis]) for axis in AXIS_NAMES if axis in edition["items"]]
    if skill:
        nav.append(("habilidade", "Estudo"))
    nav_html = (
        '<nav class="nav" aria-label="Seções">' + "".join(f'<a href="#{key}">{_esc(name)}</a>' for key, name in nav) + "</nav>"
        if nav
        else ""
    )
    body = "".join(_axis_html(axis, edition["items"][axis], edition["date"]) for axis in AXIS_NAMES if axis in edition["items"])
    if skill:
        body += _skill_html(skill, prefix)
    if not body:
        body = '<p class="empty">Hoje não achei novidades que valham a leitura.</p>'
    return (
        _head(title, line, prefix)
        + '<body><div class="progress" aria-hidden="true"></div><div class="wrap">'
        + _screen(f"Bom dia, {weekday}.", line, chip, prefix)
        + nav_html
        + f"<main>{body}</main>"
        + _footer(prefix, prev_page, next_page, archive_href)
        + f'</div><script src="{prefix}assets/site.js" defer></script></body></html>'
    )


def _headline(edition: dict) -> str:
    for items in edition["items"].values():
        if items:
            return items[0]["title"]
    return "Sem novidades"


def render_archive(editions: list[dict], prefix: str = "") -> str:
    """Lista das edições, da mais recente para a mais antiga. `editions` já vem ordenada."""
    rows = []
    for position, edition in enumerate(editions):
        day = _date_of(edition)
        total = sum(len(items) for items in edition["items"].values())
        skill = edition.get("skill")
        detail = f"{total} {'item' if total == 1 else 'itens'}" + (f" · {skill['name']}" if skill else "")
        today = " today" if position == 0 else ""
        label = "Hoje" if position == 0 else _headline(edition)
        link = "index.html" if position == 0 else f"edicoes/{edition['date']}.html"
        rows.append(
            f'<a class="row{today}" href="{prefix}{link}"><div class="d">{day.day:02d}'
            f"<small>{_esc(WEEKDAYS[day.weekday()][:3])}</small></div>"
            f'<div class="t">{_esc(label)}<small>{_esc(detail)}</small></div></a>'
        )
    listing = "".join(rows) if rows else '<p class="empty">Ainda não há edições. A primeira chega às 7h.</p>'
    return (
        _head("Tech Report · Edições anteriores", "Edições anteriores do Tech Report", prefix)
        + '<body><div class="wrap">'
        + _screen("Edições anteriores", f"Uma página por dia, últimos {KEEP_DAYS} dias.", "", prefix)
        + f'<main class="arch">{listing}</main>'
        + '<footer class="foot"><nav aria-label="Voltar"><a href="index.html">Voltar para hoje</a>'
        + f'<a href="{prefix}salvos.html">Para ler depois</a></nav></footer>'
        + f'</div><script src="{prefix}assets/site.js" defer></script></body></html>'
    )


def render_saved(prefix: str = "") -> str:
    """Página 'Para ler depois'. O esqueleto é estático; a lista vem do localStorage do navegador (salvos.js)."""
    axes = "".join(f'<option value="{axis}">{_esc(name)}</option>' for axis, name in AXIS_NAMES.items())
    return (
        _head("Tech Report · Para ler depois", "Artigos que você marcou para ler depois", prefix)
        + '<body data-page="saved"><div class="wrap">'
        + _screen("Ler depois", "Carregando sua lista…", "", prefix, saved_link=False)
        + '<main class="saved"><noscript><p class="empty">Esta página precisa de JavaScript para mostrar sua lista.</p></noscript>'
        + '<div class="toolbar" hidden><label class="sel"><span>Eixo</span><select id="axis-filter"><option value="">Todos</option>'
        + axes
        + '</select></label><button type="button" class="pill" id="toggle-read" aria-pressed="false"></button></div>'
        + '<ol class="saved-list" id="saved-list"></ol>'
        + f'<div class="empty-state" id="saved-empty" hidden><img src="{prefix}assets/mascot/thinking.png" width="96" height="96" alt="Robô pensando">'
        + '<p>Nada salvo ainda. Toque em "Tenho interesse" em um item para guardá-lo aqui.</p></div>'
        + '<div class="tools"><p>Sua lista fica só neste navegador. Exporte para guardar uma cópia ou levar para outro aparelho.</p>'
        + '<div class="tool-row"><button type="button" class="pill" id="export">Exportar</button>'
        + '<label class="pill file">Importar<input type="file" id="import" accept="application/json,.json" hidden></label></div></div></main>'
        + '<footer class="foot"><nav aria-label="Voltar"><a href="index.html">Voltar para hoje</a>'
        + '<a href="arquivo.html">Todas as edições</a></nav></footer>'
        + f'</div><script src="{prefix}assets/site.js" defer></script><script src="{prefix}assets/salvos.js" defer></script></body></html>'
    )


def _load_editions(data_dir: Path) -> list[dict]:
    editions = []
    for path in sorted(data_dir.glob("*.json")):
        if not DATE_RE.match(path.stem):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and data.get("date") == path.stem and isinstance(data.get("items"), dict):
            editions.append(data)
    return sorted(editions, key=lambda edition: edition["date"], reverse=True)


def build_site(docs: str | Path, edition: dict | None, keep_days: int = KEEP_DAYS) -> list[str]:
    """Grava a edição (se houver), apaga as com mais de `keep_days` e reconstrói todas as páginas.

    Reconstruir tudo mantém os links de anterior/próxima corretos e deixa mudanças de layout valerem
    para o histórico. Devolve os caminhos (relativos a `docs`) das páginas gravadas.
    """
    root = Path(docs)
    data_dir, pages_dir = root / "data", root / "edicoes"
    data_dir.mkdir(parents=True, exist_ok=True)
    pages_dir.mkdir(parents=True, exist_ok=True)
    if edition is not None:
        (data_dir / f"{edition['date']}.json").write_text(
            json.dumps(edition, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    editions = _load_editions(data_dir)
    if editions:
        cutoff = (_date_of(editions[0]) - timedelta(days=keep_days)).isoformat()
        for old in [e for e in editions if e["date"] < cutoff]:
            (data_dir / f"{old['date']}.json").unlink(missing_ok=True)
            (pages_dir / f"{old['date']}.html").unlink(missing_ok=True)
        editions = [e for e in editions if e["date"] >= cutoff]
    written = []
    for index, current in enumerate(editions):
        newer = editions[index - 1] if index > 0 else None
        older = editions[index + 1] if index + 1 < len(editions) else None
        prev_page = f"{older['date']}.html" if older else None
        next_page = ("../index.html" if index - 1 == 0 else f"{newer['date']}.html") if newer else None
        page = render_edition(current, "../", prev_page, next_page, "../arquivo.html")
        (pages_dir / f"{current['date']}.html").write_text(page, encoding="utf-8")
        written.append(f"edicoes/{current['date']}.html")
    if editions:
        older = editions[1] if len(editions) > 1 else None
        index_page = render_edition(editions[0], "", f"edicoes/{older['date']}.html" if older else None, None, "arquivo.html")
        (root / "index.html").write_text(index_page, encoding="utf-8")
        written.append("index.html")
    (root / "arquivo.html").write_text(render_archive(editions), encoding="utf-8")
    written.append("arquivo.html")
    (root / "salvos.html").write_text(render_saved(), encoding="utf-8")
    written.append("salvos.html")
    return written


def edition_url(base_url: str, edition_date: str) -> str:
    """Endereço público da edição do dia. A mais recente vive na raiz, mas o link por data nunca muda."""
    return f"{base_url.rstrip('/')}/edicoes/{edition_date}.html"
