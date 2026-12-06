"""Leitura e validação do sources.yaml."""

from dataclasses import dataclass
from pathlib import Path

import yaml

AXES = ("ia", "dados", "dev", "design", "carreira")


class SourcesError(ValueError):
    pass


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    axis: str
    weight: int = 1
    active: bool = True


def _parse_entry(index: int, entry: object) -> Source:
    where = f"fonte #{index}"
    if not isinstance(entry, dict):
        raise SourcesError(f"{where}: esperado um bloco com name, url e axis")
    for field in ("name", "url", "axis"):
        if not isinstance(entry.get(field), str) or not entry[field].strip():
            raise SourcesError(f"{where}: campo obrigatório ausente ou vazio: {field}")
    name, url, axis = entry["name"].strip(), entry["url"].strip(), entry["axis"].strip()
    where = f"fonte '{name}'"
    if not url.startswith(("http://", "https://")):
        raise SourcesError(f"{where}: url precisa começar com http:// ou https://")
    if axis not in AXES:
        raise SourcesError(f"{where}: axis '{axis}' inválido, use um de {', '.join(AXES)}")
    weight = entry.get("weight", 1)
    if isinstance(weight, bool) or not isinstance(weight, int) or not 1 <= weight <= 5:
        raise SourcesError(f"{where}: weight precisa ser um inteiro de 1 a 5")
    active = entry.get("active", True)
    if not isinstance(active, bool):
        raise SourcesError(f"{where}: active precisa ser true ou false")
    return Source(name=name, url=url, axis=axis, weight=weight, active=active)


def load_sources(path: str | Path, only_active: bool = True) -> list[Source]:
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as error:
        raise SourcesError(f"YAML inválido em {path}: {error}") from None
    raw = data.get("sources") if isinstance(data, dict) else None
    if not isinstance(raw, list):
        raise SourcesError("o arquivo precisa ter a lista 'sources'")
    sources, seen = [], set()
    for index, entry in enumerate(raw, start=1):
        source = _parse_entry(index, entry)
        if source.url in seen:
            raise SourcesError(f"fonte '{source.name}': url repetida")
        seen.add(source.url)
        sources.append(source)
    return [s for s in sources if s.active] if only_active else sources
