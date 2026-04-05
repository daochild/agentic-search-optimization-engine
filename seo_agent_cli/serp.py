from __future__ import annotations

from abc import ABC, abstractmethod
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote_plus, unquote, urlparse
from urllib.request import Request, urlopen

from .heuristics import classify_page_type
from .models import SerpEntry

SEARCH_HEADERS = {
    "User-Agent": "agentic-search-optimization-engine/0.1 (+https://localhost)",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


class SerpError(RuntimeError):
    """Raised when a SERP provider cannot return results."""


class SerpProvider(ABC):
    name: str

    @abstractmethod
    def search(
        self,
        query: str,
        limit: int = 10,
        timeout: int = 10,
        *,
        geo: str | None = None,
        language: str | None = None,
        device: str | None = None,
        search_engine: str | None = None,
    ) -> list[SerpEntry]:
        raise NotImplementedError


class DuckDuckGoHtmlProvider(SerpProvider):
    name = "duckduckgo"

    def search(
        self,
        query: str,
        limit: int = 10,
        timeout: int = 10,
        *,
        geo: str | None = None,
        language: str | None = None,
        device: str | None = None,
        search_engine: str | None = None,
    ) -> list[SerpEntry]:
        del geo, language, device, search_engine
        url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
        request = Request(url, headers=SEARCH_HEADERS)
        try:
            with urlopen(request, timeout=timeout) as response:
                html = response.read().decode("utf-8", errors="replace")
        except HTTPError as exc:
            raise SerpError(f"SERP HTTP error: {exc.code}") from exc
        except URLError as exc:
            raise SerpError(f"SERP network error: {exc.reason}") from exc
        return parse_duckduckgo_html(html, limit=limit)


class FileSerpProvider(SerpProvider):
    name = "file"

    def __init__(self, path: str) -> None:
        self.path = Path(path)

    def search(
        self,
        query: str,
        limit: int = 10,
        timeout: int = 10,
        *,
        geo: str | None = None,
        language: str | None = None,
        device: str | None = None,
        search_engine: str | None = None,
    ) -> list[SerpEntry]:
        del query, timeout, geo, language, device, search_engine
        if not self.path.exists():
            raise SerpError(f"SERP fixture file not found: {self.path}")
        html = self.path.read_text(encoding="utf-8")
        return parse_duckduckgo_html(html, limit=limit)


class _DuckDuckGoHtmlParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.entries: list[SerpEntry] = []
        self._current_href = ""
        self._current_display_url = ""
        self._capture_title = False
        self._capture_snippet = False
        self._title_parts: list[str] = []
        self._snippet_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name.lower(): (value or "") for name, value in attrs}
        classes = set(attributes.get("class", "").split())

        if tag.lower() == "a" and {"result__a", "result-link"} & classes and attributes.get("href"):
            self._capture_title = True
            self._title_parts = []
            self._snippet_parts = []
            self._current_href = normalize_result_url(attributes["href"])
            self._current_display_url = display_url_from_href(attributes["href"])
            return

        if tag.lower() in {"a", "div", "span"} and {"result__snippet", "result-snippet"} & classes:
            self._capture_snippet = True

    def handle_endtag(self, tag: str) -> None:
        lowered = tag.lower()
        if lowered == "a" and self._capture_title and self._current_href:
            title = " ".join(part for part in self._title_parts if part).strip()
            if title:
                self.entries.append(
                    SerpEntry(
                        position=len(self.entries) + 1,
                        title=title,
                        url=self._current_href,
                        display_url=self._current_display_url,
                        snippet=" ".join(part for part in self._snippet_parts if part).strip(),
                        page_type=classify_page_type(self._current_href, title=title, snippet=" ".join(part for part in self._snippet_parts if part).strip()),
                    )
                )
            self._capture_title = False
            self._current_href = ""
            self._current_display_url = ""
            self._title_parts = []
            self._snippet_parts = []
            return

        if lowered in {"a", "div", "span"} and self._capture_snippet:
            self._capture_snippet = False

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if not text:
            return
        if self._capture_title:
            self._title_parts.append(text)
        elif self._capture_snippet and self.entries:
            self.entries[-1].snippet = (self.entries[-1].snippet + " " + text).strip()
        elif self._capture_snippet and self._current_href:
            self._snippet_parts.append(text)



def create_serp_provider(provider_name: str = "duckduckgo", source: str | None = None) -> SerpProvider:
    normalized = provider_name.lower()
    if normalized == "duckduckgo":
        return DuckDuckGoHtmlProvider()
    if normalized == "file":
        if not source:
            raise SerpError("The file SERP provider requires --serp-source.")
        return FileSerpProvider(source)
    raise SerpError(f"Unsupported SERP provider: {provider_name}")



def parse_duckduckgo_html(html: str, limit: int = 5) -> list[SerpEntry]:
    parser = _DuckDuckGoHtmlParser()
    parser.feed(html)
    unique: list[SerpEntry] = []
    seen_urls: set[str] = set()
    for entry in parser.entries:
        if entry.url in seen_urls:
            continue
        seen_urls.add(entry.url)
        unique.append(entry)
        if len(unique) >= limit:
            break
    for index, entry in enumerate(unique, start=1):
        entry.position = index
    return unique



def normalize_result_url(url: str) -> str:
    if url.startswith("//"):
        url = "https:" + url
    parsed = urlparse(url)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        params = parse_qs(parsed.query)
        if "uddg" in params and params["uddg"]:
            return unquote(params["uddg"][0])
    return url



def display_url_from_href(url: str) -> str:
    normalized = normalize_result_url(url)
    parsed = urlparse(normalized)
    if parsed.netloc:
        return parsed.netloc + parsed.path.rstrip("/")
    return normalized


def select_primary_results(results: list[SerpEntry], limit: int = 5) -> list[SerpEntry]:
    selected: list[SerpEntry] = []
    seen_page_types: set[str] = set()

    for entry in results:
        if entry.page_type not in seen_page_types:
            selected.append(entry)
            seen_page_types.add(entry.page_type)
        if len(selected) >= limit:
            return selected

    for entry in results:
        if entry in selected:
            continue
        selected.append(entry)
        if len(selected) >= limit:
            break
    return selected


