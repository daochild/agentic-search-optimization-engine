from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .crawler import FetchError, fetch_text
from .extractors import extract_seo_signals
from .heuristics import (
    build_competitor_insights,
    build_keyword_opportunities,
    build_page_insights,
    infer_niche_hypotheses,
)
from .models import AnalysisResult, CompetitorAnalysis, PageSeoData


class SeoAnalysisService:
    def analyze(
        self,
        *,
        target_source: str,
        competitor_sources: Iterable[str] | None = None,
        serp_file: str | None = None,
        max_competitors: int = 5,
        max_core_terms: int = 25,
        timeout: int = 10,
    ) -> AnalysisResult:
        warnings: list[str] = []
        target_page = self.analyze_page(target_source, timeout=timeout)
        competitor_candidates = self._merge_competitor_sources(competitor_sources or [], serp_file)
        if len(competitor_candidates) > 10:
            warnings.append("Competitor input exceeded 10 sources; truncating to the first 10 entries.")
        competitor_candidates = competitor_candidates[: min(max_competitors, 10)]

        competitor_analyses: list[CompetitorAnalysis] = []
        for source in competitor_candidates:
            try:
                competitor_page = self.analyze_page(source, timeout=timeout)
            except FetchError as exc:
                warnings.append(str(exc))
                continue
            overlap_terms = compute_overlap_terms(target_page, competitor_page)
            gap_terms = compute_gap_terms(target_page, competitor_page)
            competitor_analyses.append(
                CompetitorAnalysis(
                    source=source,
                    page=competitor_page,
                    overlap_terms=overlap_terms,
                    gap_terms=gap_terms,
                    insights=build_competitor_insights(overlap_terms, gap_terms),
                )
            )

        insights = build_page_insights(target_page)
        if not competitor_candidates:
            warnings.append("No competitor sources were provided. SERP auto-discovery is not enabled in the offline MVP.")
        niche_hypotheses = infer_niche_hypotheses(target_page.keyword_scores)
        seo_core = build_keyword_opportunities(target_page, [item.page for item in competitor_analyses], max_terms=max_core_terms)

        return AnalysisResult(
            target_url=target_page.resolved_url,
            generated_at=datetime.now(timezone.utc).isoformat(),
            niche_hypotheses=niche_hypotheses,
            target=target_page,
            competitors=competitor_analyses,
            seo_core=seo_core,
            insights=insights,
            warnings=warnings + target_page.warnings,
        )

    def analyze_page(self, source: str, timeout: int = 10) -> PageSeoData:
        fetch_result = fetch_text(source, timeout=timeout)
        signals = extract_seo_signals(fetch_result.content)
        warnings = list(fetch_result.warnings or [])
        if not signals.title:
            warnings.append("Title could not be extracted from the HTML source.")
        if not signals.headings:
            warnings.append("No H1/H2/H3 headings were extracted from the HTML source.")
        return PageSeoData(
            source=source,
            resolved_url=fetch_result.resolved_url,
            title=signals.title,
            meta_description=signals.meta_description,
            meta_keywords=signals.meta_keywords,
            headings=signals.headings,
            links=signals.links,
            language=signals.language,
            robots_txt_found=fetch_result.robots_txt_found,
            sitemap_found=fetch_result.sitemap_found,
            keyword_scores=signals.keyword_scores,
            warnings=warnings,
        )

    def _merge_competitor_sources(self, sources: Iterable[str], serp_file: str | None) -> list[str]:
        merged = [source for source in sources if source]
        if serp_file:
            merged.extend(load_serp_competitors(serp_file))
        unique: list[str] = []
        seen: set[str] = set()
        for source in merged:
            if source in seen:
                continue
            seen.add(source)
            unique.append(source)
        return unique



def compute_overlap_terms(target_page: PageSeoData, competitor_page: PageSeoData, limit: int = 7) -> list[str]:
    overlap = set(target_page.keyword_scores) & set(competitor_page.keyword_scores)
    ranked = sorted(overlap, key=lambda term: target_page.keyword_scores.get(term, 0.0) + competitor_page.keyword_scores.get(term, 0.0), reverse=True)
    return ranked[:limit]



def compute_gap_terms(target_page: PageSeoData, competitor_page: PageSeoData, limit: int = 7) -> list[str]:
    gap = set(competitor_page.keyword_scores) - set(target_page.keyword_scores)
    ranked = sorted(gap, key=lambda term: competitor_page.keyword_scores.get(term, 0.0), reverse=True)
    return ranked[:limit]



def load_serp_competitors(path_like: str) -> list[str]:
    path = Path(path_like)
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return [extract_source(item) for item in data if extract_source(item)]
    raise ValueError("SERP file must contain a JSON array of URLs or objects with a 'url' field.")



def extract_source(item: object) -> str | None:
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        value = item.get("url") or item.get("domain") or item.get("source")
        return value if isinstance(value, str) else None
    return None

