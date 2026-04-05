from __future__ import annotations

from datetime import datetime, timezone

from .analyzer import SeoAnalysisService
from .crawler import FetchError
from .models import PageSeoData, SearchContext, SearchResult
from .serp import SerpProvider, create_serp_provider, select_primary_results


class SearchService:
    def __init__(self, provider: SerpProvider | None = None) -> None:
        self.provider = provider or create_serp_provider()
        self.page_analyzer = SeoAnalysisService()

    def search(
        self,
        *,
        query: str,
        limit: int = 5,
        preserve_limit: int = 10,
        analyze_pages: bool = False,
        timeout: int = 10,
        geo: str | None = None,
        language: str | None = None,
        device: str | None = None,
        search_engine: str | None = None,
    ) -> SearchResult:
        warnings: list[str] = []
        capped_limit = min(max(limit, 1), 5)
        capped_preserve_limit = min(max(preserve_limit, capped_limit), 10)
        results = self.provider.search(
            query,
            limit=capped_preserve_limit,
            timeout=timeout,
            geo=geo,
            language=language,
            device=device,
            search_engine=search_engine,
        )
        primary_results = select_primary_results(results, limit=capped_limit)
        analyzed_pages: list[PageSeoData] = []

        if analyze_pages:
            for entry in primary_results:
                try:
                    analyzed_pages.append(self.page_analyzer.analyze_page(entry.url, timeout=timeout))
                except FetchError as exc:
                    warnings.append(str(exc))

        return SearchResult(
            query=query,
            provider=self.provider.name,
            generated_at=datetime.now(timezone.utc).isoformat(),
            results=results,
            primary_results=primary_results,
            context=SearchContext(
                geo=geo,
                language=language,
                device=device,
                search_engine=search_engine or self.provider.name,
            ),
            analyzed_pages=analyzed_pages,
            warnings=warnings,
        )
