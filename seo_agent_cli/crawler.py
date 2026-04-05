from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, url2pathname, urlopen


DEFAULT_HEADERS = {
    "User-Agent": "agentic-search-optimization-engine/0.1 (+https://localhost)",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


@dataclass(slots=True)
class FetchResult:
    source: str
    resolved_url: str
    content: str
    robots_txt_found: bool | None = None
    sitemap_found: bool | None = None
    warnings: list[str] | None = None


class FetchError(RuntimeError):
    """Raised when a resource cannot be fetched."""



def _is_http_source(source: str) -> bool:
    parsed = urlparse(source)
    return parsed.scheme in {"http", "https"}



def normalize_source(source: str) -> str:
    if source.startswith("file://"):
        return source
    if len(source) >= 2 and source[1] == ":":
        return Path(source).resolve().as_uri()
    parsed = urlparse(source)
    if parsed.scheme:
        return source
    path = Path(source)
    if path.exists():
        return path.resolve().as_uri()
    if "/" not in source and "\\" not in source:
        return f"https://{source}"
    return path.resolve().as_uri()



def fetch_text(source: str, timeout: int = 10) -> FetchResult:
    normalized = normalize_source(source)
    warnings: list[str] = []

    if normalized.startswith("file://"):
        parsed = urlparse(normalized)
        path = Path(url2pathname(parsed.path))
        if not path.exists():
            raise FetchError(f"Local file not found: {path}")
        return FetchResult(
            source=source,
            resolved_url=normalized,
            content=path.read_text(encoding="utf-8"),
            warnings=warnings,
        )

    if not _is_http_source(normalized):
        raise FetchError(f"Unsupported source: {source}")

    request = Request(normalized, headers=DEFAULT_HEADERS)
    try:
        with urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
            resolved_url = response.geturl()
    except HTTPError as exc:
        raise FetchError(f"HTTP error for {normalized}: {exc.code}") from exc
    except URLError as exc:
        raise FetchError(f"Network error for {normalized}: {exc.reason}") from exc

    robots_found = None
    sitemap_found = None
    parsed = urlparse(resolved_url)
    if parsed.scheme in {"http", "https"}:
        base_url = f"{parsed.scheme}://{parsed.netloc}"
        robots_found = probe_exists(urljoin(base_url, "/robots.txt"), timeout=timeout)
        sitemap_found = probe_exists(urljoin(base_url, "/sitemap.xml"), timeout=timeout)
        if robots_found is False:
            warnings.append("robots.txt was not found")
        if sitemap_found is False:
            warnings.append("sitemap.xml was not found")

    return FetchResult(
        source=source,
        resolved_url=resolved_url,
        content=body,
        robots_txt_found=robots_found,
        sitemap_found=sitemap_found,
        warnings=warnings,
    )



def probe_exists(url: str, timeout: int = 5) -> bool | None:
    request = Request(url, headers=DEFAULT_HEADERS, method="HEAD")
    try:
        with urlopen(request, timeout=timeout) as response:
            return 200 <= response.status < 400
    except HTTPError as exc:
        if exc.code == 405:
            return probe_exists_via_get(url, timeout=timeout)
        return False
    except URLError:
        return False



def probe_exists_via_get(url: str, timeout: int = 5) -> bool | None:
    request = Request(url, headers=DEFAULT_HEADERS)
    try:
        with urlopen(request, timeout=timeout) as response:
            return 200 <= response.status < 400
    except (HTTPError, URLError):
        return False

