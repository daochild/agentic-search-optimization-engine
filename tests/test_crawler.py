from __future__ import annotations

from email.message import Message
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from seo_agent_cli.crawler import FetchError, fetch_text, normalize_source, probe_exists


class _FakeHttpResponse:
    def __init__(self, body: str = "", *, url: str, status: int = 200) -> None:
        self._body = body.encode("utf-8")
        self._url = url
        self.status = status

    def read(self) -> bytes:
        return self._body

    def geturl(self) -> str:
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None


def _http_error(url: str, code: int, msg: str) -> HTTPError:
    return HTTPError(url=url, code=code, msg=msg, hdrs=Message(), fp=None)


class CrawlerTests(unittest.TestCase):
    def test_normalize_source_promotes_domain_to_https(self) -> None:
        self.assertEqual(normalize_source("example.com"), "https://example.com")

    @patch("seo_agent_cli.crawler.urlopen")
    def test_fetch_text_remote_http_success_and_probes(self, mock_urlopen) -> None:
        def side_effect(request, timeout=10):
            method = getattr(request, "method", None) or request.get_method()
            url = request.full_url
            if url == "https://example.com" and method == "GET":
                return _FakeHttpResponse(
                    "<html><head><title>Remote page</title></head><body>Hello</body></html>",
                    url="https://example.com/",
                )
            if url == "https://example.com/robots.txt" and method == "HEAD":
                return _FakeHttpResponse(url=url, status=200)
            if url == "https://example.com/sitemap.xml" and method == "HEAD":
                raise _http_error(url, 404, "not found")
            raise AssertionError(f"Unexpected request: {method} {url}")

        mock_urlopen.side_effect = side_effect

        result = fetch_text("https://example.com", timeout=7)

        self.assertEqual(result.resolved_url, "https://example.com/")
        self.assertIn("Remote page", result.content)
        self.assertTrue(result.robots_txt_found)
        self.assertFalse(result.sitemap_found)
        self.assertIn("sitemap.xml was not found", result.warnings)

    @patch("seo_agent_cli.crawler.urlopen")
    def test_probe_exists_falls_back_to_get_on_405(self, mock_urlopen) -> None:
        def side_effect(request, timeout=5):
            method = getattr(request, "method", None) or request.get_method()
            if method == "HEAD":
                raise _http_error(request.full_url, 405, "method not allowed")
            return _FakeHttpResponse(url=request.full_url, status=200)

        mock_urlopen.side_effect = side_effect

        self.assertTrue(probe_exists("https://example.com/robots.txt"))

    @patch("seo_agent_cli.crawler.urlopen", side_effect=_http_error("https://example.com", 500, "server error"))
    def test_fetch_text_http_error_raises_fetch_error(self, mock_urlopen) -> None:
        with self.assertRaises(FetchError):
            fetch_text("https://example.com")

    @patch("seo_agent_cli.crawler.urlopen", side_effect=URLError("connection refused"))
    def test_fetch_text_network_error_raises_fetch_error(self, mock_urlopen) -> None:
        with self.assertRaises(FetchError):
            fetch_text("https://example.com")


if __name__ == "__main__":
    unittest.main()

