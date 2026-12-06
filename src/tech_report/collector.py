"""Coletor de feeds RSS/Atom: busca, janela de tempo, dedup e limite por fonte."""

import calendar
import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable

import feedparser

from .sources import AXES, Source

USER_AGENT = "tech-report/0.1 (+https://github.com/joaovictorbelo/tech-report)"
ACCEPT = "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"
MAX_BYTES = 5_000_000
SUMMARY_LIMIT = 400
TRACKING_PARAMS = {"fbclid", "gclid", "ref", "ref_src", "mc_cid", "mc_eid", "igshid"}


class FeedError(RuntimeError):
    pass


@dataclass(frozen=True)
class Item:
    title: str
    url: str
    source: str
    axis: str
    weight: int
    published: datetime | None
    summary: str


def canonical_url(url: str) -> str:
    """Normaliza a URL para comparar duplicatas: sem fragmento, rastreadores nem barra final."""
    parts = urllib.parse.urlsplit(url.strip())
    query = sorted(
        (key, value)
        for key, value in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in TRACKING_PARAMS
    )
    path = parts.path.rstrip("/") or "/"
    return urllib.parse.urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), path, urllib.parse.urlencode(query), "")
    )


def normalize_title(title: str) -> str:
    return re.sub(r"\W+", " ", title.casefold()).strip()


def clean_summary(raw: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw or ""))
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > SUMMARY_LIMIT:
        text = text[:SUMMARY_LIMIT].rsplit(" ", 1)[0].rstrip() + "…"
    return text


def _entry_datetime(entry: dict) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        value = entry.get(key)
        if value:
            return datetime.fromtimestamp(calendar.timegm(value), tz=timezone.utc)
    return None


def parse_feed(content: bytes, source: Source) -> list[Item]:
    """Converte o conteúdo de um feed em itens. Itens sem data ficam com published=None."""
    parsed = feedparser.parse(content)
    # version vazio = formato não reconhecido (ex.: página HTML no lugar do feed).
    if not parsed.version or (parsed.bozo and not parsed.entries):
        raise FeedError("conteúdo não é um feed RSS/Atom legível")
    items = []
    for entry in parsed.entries:
        title = (entry.get("title") or "").strip()
        link = (entry.get("link") or "").strip()
        if not title or not link.startswith(("http://", "https://")):
            continue
        items.append(
            Item(
                title=html.unescape(title),
                url=link,
                source=source.name,
                axis=source.axis,
                weight=source.weight,
                published=_entry_datetime(entry),
                summary=clean_summary(entry.get("summary") or ""),
            )
        )
    return items


def fetch(url: str, timeout: int = 20) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": ACCEPT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read(MAX_BYTES)
    except urllib.error.HTTPError as error:
        raise FeedError(f"HTTP {error.code}") from None
    except (urllib.error.URLError, OSError):
        raise FeedError("sem conexão ou tempo esgotado") from None


def within_window(items: list[Item], now: datetime, hours: int = 24) -> list[Item]:
    limit = now - timedelta(hours=hours)
    return [i for i in items if i.published is not None and limit <= i.published <= now]


def _rank_key(item: Item) -> tuple[int, float]:
    return (-item.weight, -(item.published.timestamp() if item.published else 0.0))


def dedupe(items: list[Item]) -> list[Item]:
    """Remove duplicatas por URL canônica ou título normalizado, mantendo o item de maior peso."""
    seen_urls, seen_titles, kept = set(), set(), []
    for item in sorted(items, key=_rank_key):
        url, title = canonical_url(item.url), normalize_title(item.title)
        if url in seen_urls or title in seen_titles:
            continue
        seen_urls.add(url)
        seen_titles.add(title)
        kept.append(item)
    return kept


def cap_per_source(items: list[Item], limit: int) -> list[Item]:
    """Mantém os `limit` itens mais recentes de cada fonte."""
    counts: dict[str, int] = {}
    kept = []
    for item in sorted(items, key=lambda i: -(i.published.timestamp() if i.published else 0.0)):
        if counts.get(item.source, 0) < limit:
            counts[item.source] = counts.get(item.source, 0) + 1
            kept.append(item)
    return kept


@dataclass
class CollectResult:
    items: dict[str, list[Item]]
    errors: list[tuple[str, str]] = field(default_factory=list)
    read: int = 0

    @property
    def total(self) -> int:
        return sum(len(items) for items in self.items.values())


def _load(
    source: Source,
    fetcher: Callable[[str], bytes],
    retries: int = 1,
    retry_delay: float = 2.0,
) -> tuple[Source, list[Item], str | None]:
    """Lê um feed, repetindo uma vez em falhas de rede ou de formato (instabilidade pontual)."""
    for attempt in range(retries + 1):
        try:
            return source, parse_feed(fetcher(source.url), source), None
        except FeedError as error:
            if attempt == retries:
                return source, [], str(error)
            time.sleep(retry_delay)
        except Exception as error:  # um feed quebrado não pode derrubar a coleta inteira
            return source, [], f"erro inesperado: {type(error).__name__}"
    raise AssertionError("inalcançável")


def collect(
    sources: list[Source],
    fetcher: Callable[[str], bytes] = fetch,
    now: datetime | None = None,
    hours: int = 24,
    per_source: int = 5,
    workers: int = 8,
    retry_delay: float = 2.0,
) -> CollectResult:
    now = now or datetime.now(timezone.utc)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        loaded = list(pool.map(lambda s: _load(s, fetcher, retry_delay=retry_delay), sources))
    errors = [(source.name, message) for source, _, message in loaded if message]
    everything = [item for _, items, _ in loaded for item in items]
    candidates = cap_per_source(dedupe(within_window(everything, now, hours)), per_source)
    by_axis = {axis: [] for axis in AXES}
    for item in sorted(candidates, key=_rank_key):
        by_axis[item.axis].append(item)
    return CollectResult(items=by_axis, errors=errors, read=len(everything))


def to_json(result: CollectResult, now: datetime, hours: int) -> dict:
    return {
        "generated_at": now.isoformat(),
        "window_hours": hours,
        "items": {
            axis: [
                {
                    "title": i.title,
                    "url": i.url,
                    "source": i.source,
                    "weight": i.weight,
                    "published": i.published.isoformat() if i.published else None,
                    "summary": i.summary,
                }
                for i in items
            ]
            for axis, items in result.items.items()
        },
        "errors": [{"source": name, "error": message} for name, message in result.errors],
    }


@dataclass(frozen=True)
class FeedStatus:
    source: Source
    error: str | None
    entries: int = 0
    dated: int = 0
    newest: datetime | None = None


def check_sources(
    sources: list[Source],
    fetcher: Callable[[str], bytes] = fetch,
    workers: int = 8,
    retry_delay: float = 2.0,
) -> list[FeedStatus]:
    def check(source: Source) -> FeedStatus:
        _, items, error = _load(source, fetcher, retry_delay=retry_delay)
        dates = [i.published for i in items if i.published]
        return FeedStatus(source, error, len(items), len(dates), max(dates) if dates else None)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(check, sources))
