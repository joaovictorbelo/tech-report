"""Busca o texto dos artigos para a escrita, só com a biblioteca padrão."""

import re
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from typing import Callable

from .collector import ACCEPT, USER_AGENT

MAX_BYTES = 1_500_000
SKIP_TAGS = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg", "template"}
BLOCK_TAGS = {"p", "li", "blockquote", "h1", "h2", "h3"}
MIN_PARAGRAPH = 40


class ArticleGone(RuntimeError):
    """O link não existe mais (404 ou 410)."""


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip_depth = 0
        self.tag: str | None = None
        self.buffer: list[str] = []
        self.paragraphs: list[str] = []

    def _flush(self) -> None:
        text = re.sub(r"\s+", " ", "".join(self.buffer)).strip()
        if text and (len(text) >= MIN_PARAGRAPH or (self.tag or "").startswith("h")):
            self.paragraphs.append(text)
        self.buffer, self.tag = [], None

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in SKIP_TAGS:
            self.skip_depth += 1
        elif tag in BLOCK_TAGS and not self.skip_depth:
            self._flush()
            self.tag = tag

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP_TAGS:
            self.skip_depth = max(0, self.skip_depth - 1)
        elif tag in BLOCK_TAGS and not self.skip_depth:
            self._flush()

    def handle_data(self, data: str) -> None:
        if self.tag and not self.skip_depth:
            self.buffer.append(data)


def extract_text(html: str, max_chars: int) -> str:
    """Extrai os parágrafos legíveis de uma página HTML, limitado a `max_chars`."""
    parser = _TextExtractor()
    parser.feed(html)
    parser._flush()
    text = "\n".join(parser.paragraphs)
    if len(text) > max_chars:
        text = text[:max_chars].rsplit(" ", 1)[0].rstrip() + "…"
    return text


def fetch_article(url: str, max_chars: int = 5000, timeout: int = 15) -> str:
    """Devolve o texto do artigo, ou "" se não der para ler. Levanta ArticleGone em 404/410."""
    if not url.startswith(("http://", "https://")):
        return ""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": ACCEPT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if "html" not in (response.headers.get_content_type() or ""):
                return ""
            charset = response.headers.get_content_charset() or "utf-8"
            html = response.read(MAX_BYTES).decode(charset, errors="replace")
    except urllib.error.HTTPError as error:
        if error.code in (404, 410):
            raise ArticleGone(f"HTTP {error.code}") from None
        return ""
    except (urllib.error.URLError, OSError, LookupError):
        return ""
    return extract_text(html, max_chars)


def fetch_articles(
    urls: list[str],
    max_chars: int = 5000,
    fetch: Callable[[str, int], str] = fetch_article,
    workers: int = 8,
) -> list[str | None]:
    """Busca vários artigos em paralelo. `None` marca um link que não existe mais."""

    def load(url: str) -> str | None:
        try:
            return fetch(url, max_chars)
        except ArticleGone:
            return None
        except Exception:  # uma página problemática não pode derrubar a rotina
            return ""

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(load, urls))
