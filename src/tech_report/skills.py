"""Mapa de habilidades (skills.yaml) e escolha da habilidade do dia. Sem rede."""

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .sources import AXES

LEVELS = ("básico", "intermediário", "avançado")


class SkillsError(ValueError):
    pass


@dataclass(frozen=True)
class Link:
    title: str
    url: str


@dataclass(frozen=True)
class Skill:
    id: str
    area: str
    name: str
    level: str
    goal: str
    links: tuple[Link, ...] = field(default_factory=tuple)


def _text(entry: dict, key: str, where: str) -> str:
    value = entry.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SkillsError(f"{where}: '{key}' precisa ser um texto não vazio")
    return value.strip()


def load_skills(path: str | Path = "skills.yaml") -> list[Skill]:
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as error:
        raise SkillsError(f"YAML inválido em {path}: {error}") from None
    entries = data.get("skills") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries:
        raise SkillsError("o arquivo precisa ter uma lista 'skills' com pelo menos uma habilidade")
    skills, seen = [], set()
    for index, entry in enumerate(entries, start=1):
        where = f"skills[{index}]"
        if not isinstance(entry, dict):
            raise SkillsError(f"{where}: cada habilidade precisa ser um mapa")
        skill_id = _text(entry, "id", where)
        if skill_id in seen:
            raise SkillsError(f"{where}: id '{skill_id}' repetido")
        seen.add(skill_id)
        area, level = _text(entry, "area", where), _text(entry, "level", where)
        if area not in AXES:
            raise SkillsError(f"{where}: area '{area}' inválida, use uma de {', '.join(AXES)}")
        if level not in LEVELS:
            raise SkillsError(f"{where}: level '{level}' inválido, use um de {', '.join(LEVELS)}")
        links = []
        for link in entry.get("links") or []:
            url = link.get("url") if isinstance(link, dict) else None
            if not isinstance(url, str) or not url.startswith(("http://", "https://")):
                raise SkillsError(f"{where}: link precisa ter 'url' http(s)")
            links.append(Link(_text(link, "title", where), url))
        skills.append(Skill(skill_id, area, _text(entry, "name", where), level, _text(entry, "goal", where), tuple(links)))
    return skills


def pick(skills: list[Skill], shown: list[dict], today: str) -> Skill:
    """Escolhe a habilidade do dia.

    Já escolhida hoje: repete (uma nova execução no mesmo dia não pula habilidades). Senão, gira
    entre as áreas e pega a primeira ainda não vista da área da vez; sem nenhuma nova, a que saiu
    há mais tempo.
    """
    by_id = {skill.id: skill for skill in skills}
    for entry in shown:
        if entry.get("date") == today and entry.get("id") in by_id:
            return by_id[entry["id"]]
    seen = {entry.get("id") for entry in shown}
    areas = [area for area in AXES if any(skill.area == area for skill in skills)]
    start = len(shown) % len(areas)
    for offset in range(len(areas)):
        area = areas[(start + offset) % len(areas)]
        for skill in skills:
            if skill.area == area and skill.id not in seen:
                return skill
    last = {}
    for entry in shown:
        last[entry.get("id")] = entry.get("date", "")
    return min(skills, key=lambda skill: (last.get(skill.id, ""), skills.index(skill)))
