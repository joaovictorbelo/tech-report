"""Leitura e validação do config.yaml."""

from dataclasses import dataclass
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


def _positive_int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ConfigError(f"{name} precisa ser um inteiro maior que zero")
    return value


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{name} precisa ser um texto não vazio")
    return value.strip()


CHANNELS = ("email", "telegram")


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
    prices = costs.get("prices_per_million_tokens") or {}
    for model, price in prices.items():
        if not isinstance(price, dict) or not all(
            isinstance(price.get(k), (int, float)) and price[k] >= 0 for k in ("input", "output")
        ):
            raise ConfigError(f"preço de {model} precisa ter input e output numéricos")
    usd_brl = costs.get("usd_brl", 6.0)
    if isinstance(usd_brl, bool) or not isinstance(usd_brl, (int, float)) or usd_brl <= 0:
        raise ConfigError("costs.usd_brl precisa ser um número maior que zero")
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
    )
    if config.min_items > config.max_items:
        raise ConfigError("ranking.min_items não pode ser maior que ranking.max_items")
    return config
