"""Leitura e validação do config.yaml."""

from dataclasses import dataclass, field
from pathlib import Path

import yaml


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    profile: str
    ranking_model: str
    writing_model: str
    min_items: int
    max_items: int
    max_per_source: int
    usd_brl: float
    prices: dict[str, dict[str, float]]
    window_hours: int = 48
    per_source: int = 5
    greeting_image: str = "docs/assets/mascot-pfp.png"
    words_per_item: int = 150
    content_chars: int = 5000
    channels: tuple[str, ...] = ("telegram",)
    axis_limits: dict[str, tuple[int, int]] = field(default_factory=dict)
    site_url: str = "https://joaovictorbelo.github.io/tech-report/"
    site_keep_days: int = 30
    daily_alert_brl: float = 1.0
    monthly_cap_brl: float = 30.0

    def limits(self, axis: str) -> tuple[int, int]:
        """(mínimo, máximo) de itens do eixo: o limite próprio do eixo, se houver, ou o padrão."""
        return self.axis_limits.get(axis, (self.min_items, self.max_items))


def _positive_int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ConfigError(f"{name} precisa ser um inteiro maior que zero")
    return value


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{name} precisa ser um texto não vazio")
    return value.strip()


CHANNELS = ("email", "telegram")


def _axis_limits(value: object) -> dict[str, tuple[int, int]]:
    from .sources import AXES

    if not isinstance(value, dict):
        raise ConfigError("ranking.axis_limits precisa ser um mapa de eixo para limites")
    limits = {}
    for axis, limit in value.items():
        if axis not in AXES:
            raise ConfigError(f"ranking.axis_limits: eixo '{axis}' inválido, use um de {', '.join(AXES)}")
        if not isinstance(limit, dict):
            raise ConfigError(f"ranking.axis_limits.{axis} precisa ter min_items e max_items")
        low = _positive_int(limit.get("min_items"), f"ranking.axis_limits.{axis}.min_items")
        high = _positive_int(limit.get("max_items"), f"ranking.axis_limits.{axis}.max_items")
        if low > high:
            raise ConfigError(f"ranking.axis_limits.{axis}: min_items não pode ser maior que max_items")
        limits[axis] = (low, high)
    return limits


def _site_url(value: object) -> str:
    text = _text(value, "site.base_url")
    if not text.startswith(("https://", "http://")):
        raise ConfigError("site.base_url precisa começar com https://")
    return text.rstrip("/") + "/"


def _channels(value: object) -> tuple[str, ...]:
    if not isinstance(value, list) or not value or any(c not in CHANNELS for c in value):
        raise ConfigError(f"delivery.channels precisa ser uma lista com itens de {list(CHANNELS)}")
    return tuple(dict.fromkeys(value))


def load_config(path: str | Path = "config.yaml") -> Config:
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as error:
        raise ConfigError(f"YAML inválido em {path}: {error}") from None
    if not isinstance(data, dict):
        raise ConfigError("o arquivo precisa ser um mapa de chaves")
    models = data.get("models") or {}
    ranking = data.get("ranking") or {}
    costs = data.get("costs") or {}
    collect = data.get("collect") or {}
    telegram = data.get("telegram") or {}
    writing = data.get("writing") or {}
    delivery = data.get("delivery") or {}
    site = data.get("site") or {}
    prices = costs.get("prices_per_million_tokens") or {}
    for model, price in prices.items():
        if not isinstance(price, dict) or not all(
            isinstance(price.get(k), (int, float)) and price[k] >= 0 for k in ("input", "output")
        ):
            raise ConfigError(f"preço de {model} precisa ter input e output numéricos")
    usd_brl = costs.get("usd_brl", 6.0)
    if isinstance(usd_brl, bool) or not isinstance(usd_brl, (int, float)) or usd_brl <= 0:
        raise ConfigError("costs.usd_brl precisa ser um número maior que zero")
    limits = {}
    for key, default in (("daily_alert_brl", 1.0), ("monthly_cap_brl", 30.0)):
        value = costs.get(key, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            raise ConfigError(f"costs.{key} precisa ser um número maior que zero")
        limits[key] = float(value)
    config = Config(
        profile=_text(data.get("profile"), "profile"),
        ranking_model=_text(models.get("ranking"), "models.ranking"),
        writing_model=_text(models.get("writing"), "models.writing"),
        min_items=_positive_int(ranking.get("min_items", 5), "ranking.min_items"),
        max_items=_positive_int(ranking.get("max_items", 8), "ranking.max_items"),
        max_per_source=_positive_int(ranking.get("max_per_source", 2), "ranking.max_per_source"),
        usd_brl=float(usd_brl),
        prices={model: {k: float(v) for k, v in price.items()} for model, price in prices.items()},
        window_hours=_positive_int(collect.get("window_hours", 48), "collect.window_hours"),
        per_source=_positive_int(collect.get("per_source", 5), "collect.per_source"),
        greeting_image=_text(telegram.get("greeting_image", "docs/assets/mascot-pfp.png"), "telegram.greeting_image"),
        words_per_item=_positive_int(writing.get("words_per_item", 150), "writing.words_per_item"),
        content_chars=_positive_int(writing.get("content_chars", 5000), "writing.content_chars"),
        channels=_channels(delivery.get("channels", ["telegram"])),
        axis_limits=_axis_limits(ranking.get("axis_limits") or {}),
        site_url=_site_url(site.get("base_url", "https://joaovictorbelo.github.io/tech-report/")),
        site_keep_days=_positive_int(site.get("keep_days", 30), "site.keep_days"),
        daily_alert_brl=limits["daily_alert_brl"],
        monthly_cap_brl=limits["monthly_cap_brl"],
    )
    if config.min_items > config.max_items:
        raise ConfigError("ranking.min_items não pode ser maior que ranking.max_items")
    return config
