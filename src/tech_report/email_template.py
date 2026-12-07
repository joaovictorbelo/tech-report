"""Template do e-mail diário (HTML com estilos inline + texto simples). Funções puras, sem rede."""

import html
from dataclasses import dataclass
from datetime import datetime

from .messages import AXIS_SHORT, AXIS_TITLES, format_date, relative_time
from .site import item_id

NAVY, AMBER, OFFWHITE = "#1B2A41", "#FFB703", "#F5F5F0"
INK, MUTED = "#1F2937", "#6B7280"
FONT = "-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
MASCOT_CID = "mascot@tech-report"


@dataclass(frozen=True)
class Rendered:
    subject: str
    html: str
    text: str


def _written(item: dict) -> tuple[str, str]:
    """Devolve (o que aconteceu, por que importa); sem texto escrito, cai para o motivo do ranking."""
    if item.get("what"):
        return item["what"], item.get("why", "")
    return "", item.get("reason", "")


def _meta(item: dict, now: datetime) -> str:
    return " · ".join(part for part in (item["source"], relative_time(item.get("published"), now)) if part)


def _item_html(number: int, item: dict, now: datetime) -> str:
    what, why = _written(item)
    url = html.escape(item["url"], quote=True)
    parts = [
        f'<p style="margin:0 0 4px;font-size:17px;line-height:1.35;font-weight:700;">'
        f'<span style="color:{AMBER};">{number}.</span> '
        f'<a href="{url}" style="color:{NAVY};text-decoration:none;">{html.escape(item["title"])}</a></p>',
        f'<p style="margin:0 0 10px;font-size:13px;color:{MUTED};">{html.escape(_meta(item, now))}</p>',
    ]
    if what:
        parts.append(f'<p style="margin:0 0 10px;font-size:15px;line-height:1.55;color:{INK};">{html.escape(what)}</p>')
    if why:
        parts.append(
            f'<p style="margin:0 0 10px;padding:8px 12px;font-size:14px;line-height:1.5;color:{INK};'
            f'background:#FFF6DB;border-left:3px solid {AMBER};">💡 {html.escape(why)}</p>'
        )
    parts.append(
        f'<p style="margin:0;font-size:13px;"><a href="{url}" style="color:{NAVY};font-weight:600;">Ler o original →</a></p>'
    )
    return (
        f'<tr><td style="padding:18px 24px;border-top:1px solid #E5E7EB;font-family:{FONT};">' + "".join(parts) + "</td></tr>"
    )


def first_sentence(text: str, limit: int = 170) -> str:
    """Primeira frase do texto, no máximo `limit` caracteres (corta em palavra e põe reticências)."""
    text = " ".join(text.split())
    end = next((i + 1 for i, ch in enumerate(text) if ch in ".!?" and (i + 1 == len(text) or text[i + 1] == " ")), len(text))
    sentence = text[:end]
    if len(sentence) <= limit:
        return sentence
    return sentence[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def _short_sentence(item: dict) -> str:
    what, why = _written(item)
    return first_sentence(what or why)


def _item_short_html(item: dict, page_url: str) -> str:
    link = html.escape(f"{page_url}#i-{item_id(item['url'])}", quote=True)
    sentence = _short_sentence(item)
    parts = [
        f'<p style="margin:0 0 4px;font-size:16px;line-height:1.35;font-weight:700;">'
        f'<a href="{link}" style="color:{NAVY};text-decoration:none;">{html.escape(item["title"])}</a></p>'
    ]
    if sentence:
        parts.append(f'<p style="margin:0;font-size:14px;line-height:1.5;color:{INK};">{html.escape(sentence)}</p>')
    return f'<tr><td style="padding:12px 24px;border-top:1px solid #E5E7EB;font-family:{FONT};">' + "".join(parts) + "</td></tr>"


def _axis_short_html(axis: str, items: list[dict], page_url: str) -> str:
    header = (
        f'<tr><td style="padding:12px 24px;background:{NAVY};color:{OFFWHITE};font-family:{FONT};'
        f'font-size:15px;font-weight:700;">{html.escape(AXIS_TITLES[axis])}</td></tr>'
    )
    return header + "".join(_item_short_html(item, page_url) for item in items)


def _button_html(page_url: str, label: str) -> str:
    return (
        f'<tr><td align="center" style="padding:18px 24px;font-family:{FONT};">'
        f'<a href="{html.escape(page_url, quote=True)}" style="display:inline-block;padding:14px 26px;border-radius:99px;'
        f'background:{AMBER};color:{NAVY};font-size:16px;font-weight:700;text-decoration:none;">{html.escape(label)}</a></td></tr>'
    )


def _axis_html(axis: str, items: list[dict], now: datetime) -> str:
    header = (
        f'<tr><td style="padding:14px 24px;background:{NAVY};color:{OFFWHITE};font-family:{FONT};'
        f'font-size:16px;font-weight:700;letter-spacing:.2px;">{html.escape(AXIS_TITLES[axis])}</td></tr>'
    )
    return header + "".join(_item_html(n, item, now) for n, item in enumerate(items, start=1))


def _counts_line(counts: dict[str, int]) -> str:
    return " · ".join(f"{AXIS_SHORT[axis]} {n}" for axis, n in counts.items() if n)


def _skill_html(skill: dict) -> str:
    def para(text: str, extra: str = "") -> str:
        return f'<p style="margin:0 0 10px;font-size:15px;line-height:1.55;color:{INK};{extra}">{html.escape(text)}</p>'

    steps = "".join(
        f'<li style="margin:0 0 6px;font-size:15px;line-height:1.5;color:{INK};">{html.escape(step)}</li>'
        for step in skill["steps"]
    )
    body = [
        f'<p style="margin:0 0 4px;font-size:17px;font-weight:700;color:{NAVY};">{html.escape(skill["name"])}</p>',
        f'<p style="margin:0 0 10px;font-size:13px;color:{MUTED};">{html.escape(AXIS_SHORT[skill["area"]])} · {html.escape(skill["level"])}</p>',
        para(skill["what"]),
    ]
    if skill.get("why"):
        body.append(
            f'<p style="margin:0 0 10px;padding:8px 12px;font-size:14px;line-height:1.5;color:{INK};'
            f'background:#FFF6DB;border-left:3px solid {AMBER};">💡 {html.escape(skill["why"])}</p>'
        )
    body.append(f'<p style="margin:0 0 6px;font-size:14px;font-weight:700;color:{NAVY};">Prática (15 a 25 min)</p>')
    body.append(f'<ol style="margin:0 0 10px;padding-left:22px;">{steps}</ol>')
    if skill.get("check"):
        body.append(para("Teste-se: " + skill["check"], "font-style:italic;"))
    if skill.get("links"):
        links = "".join(
            f'<li style="margin:0 0 4px;font-size:14px;"><a href="{html.escape(link["url"], quote=True)}" '
            f'style="color:{NAVY};font-weight:600;">{html.escape(link["title"])}</a></li>'
            for link in skill["links"]
        )
        body.append(f'<p style="margin:0 0 6px;font-size:14px;font-weight:700;color:{NAVY};">Para aprofundar</p>')
        body.append(f'<ul style="margin:0;padding-left:22px;">{links}</ul>')
    header = (
        f'<tr><td style="padding:14px 24px;background:{AMBER};color:{NAVY};font-family:{FONT};'
        f'font-size:16px;font-weight:700;">🎯 Habilidade do dia</td></tr>'
    )
    return header + f'<tr><td style="padding:18px 24px;font-family:{FONT};">' + "".join(body) + "</td></tr>"


def _skill_text(skill: dict) -> list[str]:
    lines = ["HABILIDADE DO DIA", "", f"{skill['name']} ({AXIS_SHORT[skill['area']]} · {skill['level']})", skill["what"]]
    if skill.get("why"):
        lines.append(f"-> {skill['why']}")
    lines += ["", "Prática (15 a 25 min):"] + [f"{n}. {step}" for n, step in enumerate(skill["steps"], start=1)]
    if skill.get("check"):
        lines += ["", f"Teste-se: {skill['check']}"]
    if skill.get("links"):
        lines += ["", "Para aprofundar:"] + [f"- {link['title']}: {link['url']}" for link in skill["links"]]
    return lines + [""]


def render(
    items_by_axis: dict[str, list[dict]],
    now: datetime,
    cost_brl: float | None = None,
    skill: dict | None = None,
    page_url: str | None = None,
) -> Rendered:
    """E-mail do dia. Com `page_url`, vira o resumo curto (título + uma frase por item, botão para a página);
    a habilidade do dia continua inteira. Sem `page_url`, é a edição completa no próprio e-mail."""
    counts = {axis: len(items) for axis, items in items_by_axis.items()}
    total = sum(counts.values())
    date = format_date(now)
    noun = "item" if total == 1 else "itens"
    subject = f"Tech Report · {date} · {total} {noun}" if total else f"Tech Report · {date} · sem novidades"
    summary = f"{total} {noun} para hoje: {_counts_line(counts)}" if total else "Hoje não achei novidades que valham a leitura."

    if page_url:
        sections = _button_html(page_url, "Ler a edição completa")
        sections += "".join(_axis_short_html(axis, items, page_url) for axis, items in items_by_axis.items() if items)
        sections += _skill_html(skill) if skill else ""
        sections += _button_html(page_url, "Ler a edição completa")
    else:
        sections = "".join(_axis_html(axis, items, now) for axis, items in items_by_axis.items() if items)
        sections += _skill_html(skill) if skill else ""
    footer_cost = f" · custo do dia R$ {cost_brl:.2f}".replace(".", ",") if cost_brl is not None else ""
    document = f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><title>{html.escape(subject)}</title></head>
<body style="margin:0;padding:0;background:{OFFWHITE};">
<span style="display:none;max-height:0;overflow:hidden;opacity:0;">{html.escape(summary)}</span>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{OFFWHITE};"><tr><td align="center" style="padding:16px 8px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:620px;background:#FFFFFF;border-radius:12px;overflow:hidden;">
<tr><td style="padding:24px;background:{NAVY};font-family:{FONT};">
<table role="presentation" cellpadding="0" cellspacing="0"><tr>
<td style="padding-right:14px;"><img src="cid:{MASCOT_CID}" width="56" height="56" alt="Mascote do Tech Report" style="display:block;border-radius:12px;"></td>
<td style="color:{OFFWHITE};"><div style="font-size:20px;font-weight:700;">☀️ Bom dia!</div>
<div style="font-size:14px;color:{AMBER};">{html.escape(date)}</div></td></tr></table>
<p style="margin:14px 0 0;font-size:14px;color:{OFFWHITE};">{html.escape(summary)}</p></td></tr>
{sections}
<tr><td style="padding:16px 24px;border-top:1px solid #E5E7EB;font-family:{FONT};font-size:12px;color:{MUTED};">
Tech Report · resumo automático{footer_cost}. Os textos são gerados por IA a partir dos artigos originais; confira os links.</td></tr>
</table></td></tr></table></body></html>"""

    lines = [f"Bom dia! {date}", summary, ""]
    if page_url:
        lines += [f"Edição completa: {page_url}", ""]
    for axis, items in items_by_axis.items():
        if not items:
            continue
        lines += [AXIS_TITLES[axis].upper(), ""]
        if page_url:
            for item in items:
                lines += [f"- {item['title']}"] + ([f"  {_short_sentence(item)}"] if _short_sentence(item) else [])
            lines.append("")
            continue
        for number, item in enumerate(items, start=1):
            what, why = _written(item)
            lines += [f"{number}. {item['title']}", _meta(item, now)]
            if what:
                lines.append(what)
            if why:
                lines.append(f"-> {why}")
            lines += [item["url"], ""]
    if skill:
        lines += _skill_text(skill)
    if page_url:
        lines += [f"Edição completa: {page_url}", ""]
    lines.append("Tech Report · resumo automático gerado por IA; confira os links.")
    return Rendered(subject=subject, html=document, text="\n".join(lines))
