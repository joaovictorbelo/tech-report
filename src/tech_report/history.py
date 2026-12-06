"""Histórico do que já foi enviado (history.json): habilidades do dia e links de notícias."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .collector import canonical_url

BRT = timezone(timedelta(hours=-3))
VERSION = 1
KEEP_DAYS = 30  # links mais antigos que isto saem do arquivo
DEDUPE_DAYS = 14  # links enviados nos últimos N dias não voltam como candidatos


def today(now: datetime) -> str:
    return now.astimezone(BRT).date().isoformat()


def empty() -> dict:
    return {"version": VERSION, "skills": [], "items": []}


def load(path: str | Path) -> dict:
    """Lê o histórico; arquivo ausente ou ilegível vira um histórico vazio."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty()
    if not isinstance(data, dict):
        return empty()
    return {
        "version": VERSION,
        "skills": [e for e in data.get("skills", []) if isinstance(e, dict) and e.get("id") and e.get("date")],
        "items": [e for e in data.get("items", []) if isinstance(e, dict) and e.get("url") and e.get("date")],
    }


def save(path: str | Path, data: dict, now: datetime) -> None:
    cutoff = (now.astimezone(BRT).date() - timedelta(days=KEEP_DAYS)).isoformat()
    data = {**data, "items": [e for e in data["items"] if e["date"] >= cutoff]}
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def seen_urls(data: dict, now: datetime) -> set[str]:
    """Links enviados nos últimos dias, sem contar os de hoje (uma nova execução no mesmo dia repete)."""
    current = now.astimezone(BRT).date()
    first = (current - timedelta(days=DEDUPE_DAYS)).isoformat()
    return {canonical_url(e["url"]) for e in data["items"] if first <= e["date"] < current.isoformat()}


def filter_candidates(candidates: dict[str, list[dict]], seen: set[str]) -> tuple[dict[str, list[dict]], int]:
    kept, removed = {}, 0
    for axis, items in candidates.items():
        kept[axis] = [item for item in items if canonical_url(item["url"]) not in seen]
        removed += len(items) - len(kept[axis])
    return kept, removed


def record(data: dict, now: datetime, urls: list[str], skill_id: str | None) -> dict:
    """Registra o envio de hoje, substituindo o que já tinha sido registrado hoje."""
    day = today(now)
    items = [e for e in data["items"] if e["date"] != day]
    items += [{"url": url, "date": day} for url in dict.fromkeys(canonical_url(u) for u in urls)]
    skills = [e for e in data["skills"] if e["date"] != day]
    if skill_id:
        skills.append({"id": skill_id, "date": day})
    return {"version": VERSION, "skills": skills, "items": items}
