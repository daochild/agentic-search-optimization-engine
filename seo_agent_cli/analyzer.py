from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin, urlparse

from .crawler import FetchError, fetch_text
from .extractors import extract_seo_signals
from .heuristics import (
    build_competitor_insights,
    build_crawl_insights,
    build_keyword_opportunities,
    build_page_insights,
    classify_page_type,
    infer_niche_hypotheses,
)
from .llm import DEFAULT_OLLAMA_TIMEOUT, LlmError, build_cluster_bundles, create_llm_provider
from .models import AnalysisResult, CompetitorAnalysis, PageSeoData


class SeoAnalysisService:
    def analyze(
        self,
        *,
        target_source: str,
        competitor_sources: Iterable[str] | None = None,
        serp_file: str | None = None,
        query: str | None = None,
        serp_provider_name: str = "duckduckgo",
        serp_source: str | None = None,
        geo: str | None = None,
        language: str | None = None,
        device: str | None = None,
        search_engine: str | None = None,
        crawl_site: bool = False,
        page_limit: int = 1,
        llm_provider_name: str = "local",
        llm_model: str | None = None,
        llm_host: str | None = None,
        llm_timeout: int | None = None,
        brief_audience: str = "marketing team",
        max_competitors: int = 5,
        max_core_terms: int = 25,
        timeout: int = 10,
    ) -> AnalysisResult:
        warnings: list[str] = []
        target_page = self.analyze_page(target_source, timeout=timeout)
        crawled_pages: list[PageSeoData] = []
        search_result = None

        if crawl_site and page_limit > 1:
            crawled_pages = self.crawl_site(target_page, page_limit=page_limit, timeout=timeout)

        competitor_candidates = self._merge_competitor_sources(competitor_sources or [], serp_file)
        if query:
            from .search import SearchService
            from .serp import create_serp_provider

            provider = create_serp_provider(serp_provider_name, source=serp_source)
            search_result = SearchService(provider=provider).search(
                query=query,
                limit=max_competitors,
                preserve_limit=10,
                analyze_pages=False,
                timeout=timeout,
                geo=geo,
                language=language,
                device=device,
                search_engine=search_engine,
            )
            competitor_candidates.extend(entry.url for entry in search_result.primary_results)

        if len(competitor_candidates) > 10:
            warnings.append("Competitor input exceeded 10 sources; truncating to the first 10 entries.")
        competitor_candidates = dedupe_sources(competitor_candidates)[:10]
        primary_candidates = competitor_candidates[: min(max_competitors, 5)]

        competitor_analyses: list[CompetitorAnalysis] = []
        for source in primary_candidates:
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
                insights=build_competitor_insights(overlap_terms, gap_terms, competitor_page),
                ai_compliance=check_ai_compliance(competitor_page),
                )
            )

        insights = build_page_insights(target_page) + build_crawl_insights(crawled_pages)
        target_page.warnings.extend([i for i in insights if "AI" in i])
        if not competitor_candidates:
            warnings.append("No competitor sources were provided. SERP auto-discovery is not enabled in the offline MVP.")

        niche_hypotheses = infer_niche_hypotheses(target_page.keyword_scores)
        seo_core = build_keyword_opportunities(target_page, [item.page for item in competitor_analyses], max_terms=max_core_terms)
        cluster_bundles = build_cluster_bundles(seo_core, [target_page, *crawled_pages])
        effective_llm_timeout = llm_timeout or (DEFAULT_OLLAMA_TIMEOUT if llm_provider_name == "ollama" else timeout)
        try:
            llm_provider = create_llm_provider(
                llm_provider_name,
                host=llm_host,
                model=llm_model,
                timeout=effective_llm_timeout,
            )
            niche_summary = llm_provider.summarize_niche(niche_hypotheses, target_page)
            opportunity_scores = llm_provider.score_opportunities(seo_core)
            gap_explanations = llm_provider.explain_gaps(competitor_analyses)
            page_recommendations = llm_provider.recommend_pages(cluster_bundles)
            content_brief = llm_provider.draft_content_brief(
                cluster_bundles,
                audience=brief_audience,
                target=target_page,
                query=query,
            )
        except LlmError as exc:
            if llm_provider_name != "ollama":
                raise
            warnings.append(f"Ollama enrichment failed; falling back to local provider. {exc}")
            llm_provider = create_llm_provider("local")
            niche_summary = llm_provider.summarize_niche(niche_hypotheses, target_page)
            opportunity_scores = llm_provider.score_opportunities(seo_core)
            gap_explanations = llm_provider.explain_gaps(competitor_analyses)
            page_recommendations = llm_provider.recommend_pages(cluster_bundles)
            content_brief = llm_provider.draft_content_brief(
                cluster_bundles,
                audience=brief_audience,
                target=target_page,
                query=query,
            )

        return AnalysisResult(
            target_url=target_page.resolved_url,
            generated_at=datetime.now(timezone.utc).isoformat(),
            niche_hypotheses=niche_hypotheses,
            target=target_page,
            competitors=competitor_analyses,
            seo_core=seo_core,
            insights=insights,
            query=query,
            search_result=search_result,
            crawled_pages=crawled_pages,
            niche_summary=niche_summary,
            opportunity_scores=opportunity_scores,
            gap_explanations=gap_explanations,
            page_recommendations=page_recommendations,
            cluster_bundles=cluster_bundles,
            content_brief=content_brief,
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
            page_type=classify_page_type(fetch_result.resolved_url, title=signals.title, snippet=signals.meta_description, headings=signals.headings),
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

    def crawl_site(self, seed_page: PageSeoData, page_limit: int = 3, timeout: int = 10) -> list[PageSeoData]:
        discovered: list[PageSeoData] = []
        seen: set[str] = {seed_page.resolved_url}

        for link in seed_page.links:
            if len(discovered) >= max(page_limit - 1, 0):
                break
            resolved = resolve_link_source(seed_page.resolved_url, link)
            if not resolved or resolved in seen or not is_internal_link(seed_page.resolved_url, resolved):
                continue
            seen.add(resolved)
            try:
                discovered.append(self.analyze_page(resolved, timeout=timeout))
            except FetchError:
                continue
        return discovered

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


def dedupe_sources(sources: Iterable[str]) -> list[str]:
    unique: list[str] = []
    seen: set[str] = set()
    for source in sources:
        if source in seen:
            continue
        seen.add(source)
        unique.append(source)
    return unique


def is_internal_link(base_url: str, candidate: str) -> bool:
    base = urlparse(base_url)
    target = urlparse(candidate)
    if base.scheme == "file" and target.scheme == "file":
        return True
    return bool(base.netloc and base.netloc == target.netloc)


def resolve_link_source(base_url: str, link: str) -> str | None:
    if not link or link.startswith("#") or link.startswith("mailto:") or link.startswith("tel:"):
        return None
    base = urlparse(base_url)
    if base.scheme == "file":
        base_path = Path(base.path)
        if link.startswith("/"):
            return (base_path.parent / link.lstrip("/")).resolve().as_uri()
        return (base_path.parent / link).resolve().as_uri()
    return urljoin(base_url, link)


def check_ai_compliance(page: PageSeoData) -> list[str]:
    recommendations: list[str] = []
    if page.has_ai_images is True:
        recommendations.append("AI images detected; ensure IPTC DigitalSourceType=TrainedAlgorithmicMedia")
    if page.has_ai_generated_text is True:
        recommendations.append("AI text generated; consider adding content creation disclosure for users")
    if page.ai_content_disclosure:
        recommendations.append(f"AI disclosure found: {page.ai_content_disclosure}")
    if not recommendations:
        recommendations.append("No AI content detected")
    return recommendations


