from __future__ import annotations
from datetime import datetime, timezone
from .analyzer import SeoAnalysisService
from .crawler import FetchError
from .models import PageSeoData, SearchResult
from .serp import SerpProvider, create_serp_provider
class SearchService:
    def __init__(self, provider: SerpProvider | None = None) -> None:
        self.provider = provider or create_serp_provider()
        self.page_analyzer = SeoAnalysisService()
    def search(
        self,
        *,
        query: str,
        limit: int = 5,
        analyze_pages: bool = False,
        timeout: int = 10,
    ) -> SearchResult:
        warnings: list[str] = []
        results = self.provider.search(query, limit=limit, timeout=timeout)
        analyzed_pages: list[PageSeoData] = []
        if analyze_pages:
            for entry in results:
                try:
                    analyzed_pages.append(self.page_analyzer.analyze_page(entry.url, timeout=timeout))
                except FetchError as exc:
                    warnings.append(str(exc))
        return SearchResult(
            query=query,
            provider=self.provider.name,
            generated_at=datetime.now(timezone.utc).isoformat(),
            results=results,
            analyzed_pages=analyzed_pages,
            warnings=warnings,
        )
