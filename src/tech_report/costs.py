"""Log diário de custo (costs.json) e alertas de gasto. Valores em reais, sem dados pessoais."""

import json
from datetime import date, datetime, timedelta
from pathlib import Path

KEEP_DAYS = 120


def empty() -> dict:
    return {"version": 1, "days": {}}


def load(path: str | Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty()
    days = data.get("days") if isinstance(data, dict) else None
    if not isinstance(days, dict):
        return empty()
    clean = {}
    for day, entry in days.items():
        try:
            date.fromisoformat(day)
            clean[day] = {"brl": float(entry["brl"]), "runs": int(entry.get("runs", 1))}
        except (ValueError, KeyError, TypeError):
            continue
    return {"version": 1, "days": clean}


def record(data: dict, day: str, brl: float) -> dict:
    """Soma o custo de uma execução ao dia (uma nova execução no mesmo dia também gasta)."""
    days = dict(data["days"])
    previous = days.get(day, {"brl": 0.0, "runs": 0})
    days[day] = {"brl": round(previous["brl"] + brl, 4), "runs": previous["runs"] + 1}
    return {"version": 1, "days": days}


def save(path: str | Path, data: dict, today: str) -> None:
    cutoff = (date.fromisoformat(today) - timedelta(days=KEEP_DAYS)).isoformat()
    days = {day: entry for day, entry in sorted(data["days"].items()) if day >= cutoff}
    Path(path).write_text(json.dumps({"version": 1, "days": days}, indent=1) + "\n", encoding="utf-8")


def day_total(data: dict, day: str) -> float:
    return data["days"].get(day, {}).get("brl", 0.0)


def month_total(data: dict, day: str) -> float:
    prefix = day[:7]
    return round(sum(entry["brl"] for key, entry in data["days"].items() if key.startswith(prefix)), 4)


def projected_month(data: dict, day: str) -> float:
    """Projeção simples: média dos dias com custo no mês, vezes os dias do mês."""
    current = date.fromisoformat(day)
    spent = [e["brl"] for k, e in data["days"].items() if k.startswith(day[:7])]
    if not spent:
        return 0.0
    next_month = (current.replace(day=28) + timedelta(days=4)).replace(day=1)
    days_in_month = (next_month - current.replace(day=1)).days
    return round(sum(spent) / len(spent) * days_in_month, 2)


def warnings(data: dict, day: str, daily_alert: float, monthly_cap: float) -> list[str]:
    """Textos de alerta (vazio se está tudo dentro dos limites)."""
    found = []
    today = day_total(data, day)
    if today > daily_alert:
        found.append(f"Gasto de hoje: R$ {today:.2f} (limite diário R$ {daily_alert:.2f}).")
    month = month_total(data, day)
    if month > monthly_cap:
        found.append(f"Gasto do mês: R$ {month:.2f}, acima do teto de R$ {monthly_cap:.2f}.")
    else:
        projected = projected_month(data, day)
        if projected > monthly_cap:
            found.append(f"No ritmo atual o mês fecha em R$ {projected:.2f}, acima do teto de R$ {monthly_cap:.2f}.")
    return found
