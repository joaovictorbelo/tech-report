"""Formatação das mensagens do Telegram (HTML). Funções puras, sem rede."""

import html
from datetime import datetime, timedelta, timezone

BRT = timezone(timedelta(hours=-3))
WEEKDAYS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MONTHS = [
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]
AXIS_TITLES = {
    "ia": "🤖 IA aplicada",
    "dados": "📊 Dados e ML",
    "dev": "💻 Desenvolvimento",
    "design": "🎨 Design",
    "carreira": "🚀 Carreira e mercado",
}
AXIS_SHORT = {"ia": "IA", "dados": "Dados", "dev": "Dev", "design": "Design", "carreira": "Carreira"}
TELEGRAM_LIMIT = 4000  # margem sob o limite de 4096 caracteres


def format_date(now: datetime) -> str:
    local = now.astimezone(BRT)
    return f"{WEEKDAYS[local.weekday()].capitalize()}, {local.day} de {MONTHS[local.month - 1]}"


def relative_time(published: str | None, now: datetime) -> str:
    if not published:
        return ""
    hours = int((now - datetime.fromisoformat(published)).total_seconds() // 3600)
    if hours < 1:
        return "há menos de 1 h"
    if hours < 24:
        return f"há {hours} h"
    days = hours // 24
    return "há 1 dia" if days == 1 else f"há {days} dias"


def greeting_caption(now: datetime, counts: dict[str, int]) -> str:
    head = f"☀️ <b>Bom dia!</b> {format_date(now)}"
    total = sum(counts.values())
    if total == 0:
        return f"{head}\nHoje não achei novidades que valham a leitura."
    parts = " · ".join(f"{AXIS_SHORT[axis]} {n}" for axis, n in counts.items() if n)
    noun = "item" if total == 1 else "itens"
    return f"{head}\n{total} {noun} para hoje: {parts}"


def format_item(number: int, item: dict, now: datetime) -> str:
    title = html.escape(item["title"])
    url = html.escape(item["url"], quote=True)
    meta = " · ".join(
        part for part in (html.escape(item["source"]), relative_time(item.get("published"), now)) if part
    )
    head = f'<b>{number}. <a href="{url}">{title}</a></b>\n<i>{meta}</i>'
    if item.get("what"):
        body = html.escape(item["what"])
        if item.get("why"):
            body += f"\n\n💡 {html.escape(item['why'])}"
    else:  # sem texto escrito: cai para o motivo do ranking
        body = f"💡 {html.escape(item['reason'])}"
    return f"{head}\n{body}"


def skill_message(skill: dict) -> str:
    """Mensagem HTML da habilidade do dia (Telegram)."""
    head = f"🎯 <b>Habilidade do dia: {html.escape(skill['name'])}</b>\n<i>{html.escape(AXIS_SHORT[skill['area']])} · {html.escape(skill['level'])}</i>"
    parts = [head, html.escape(skill["what"])]
    if skill.get("why"):
        parts.append(f"💡 {html.escape(skill['why'])}")
    steps = "\n".join(f"{n}. {html.escape(step)}" for n, step in enumerate(skill["steps"], start=1))
    parts.append(f"<b>Prática (15 a 25 min)</b>\n{steps}")
    if skill.get("check"):
        parts.append(f"<b>Teste-se:</b> {html.escape(skill['check'])}")
    if skill.get("links"):
        links = "\n".join(
            f'• <a href="{html.escape(link["url"], quote=True)}">{html.escape(link["title"])}</a>' for link in skill["links"]
        )
        parts.append(f"<b>Para aprofundar</b>\n{links}")
    return "\n\n".join(parts)


def axis_messages(axis: str, items: list[dict], now: datetime) -> list[str]:
    """Monta as mensagens de um eixo, quebrando entre itens para caber no limite do Telegram."""
    title = AXIS_TITLES[axis]
    chunks, text, has_item = [], f"<b>{title}</b>", False
    for number, item in enumerate(items, start=1):
        entry = "\n\n" + format_item(number, item, now)
        if has_item and len(text) + len(entry) > TELEGRAM_LIMIT:
            chunks.append(text)
            text, has_item = f"<b>{title} (continuação)</b>", False
        text += entry
        has_item = True
    chunks.append(text)
    return chunks
