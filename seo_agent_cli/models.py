from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class NicheHypothesis:
    name: str
    confidence: float
    evidence: list[str] = field(default_factory=list)


@dataclass(slots=True)
class NicheEvidenceSummary:
    summary: str
    confidence_band: str
    supporting_evidence: list[str] = field(default_factory=list)


@dataclass(slots=True)
class PageSeoData:
    source: str
    resolved_url: str
    page_type: str
    title: str
    meta_description: str
    meta_keywords: list[str]
    headings: list[str]
    links: list[str]
    language: str | None
    robots_txt_found: bool | None
    sitemap_found: bool | None
    keyword_scores: dict[str, float]
    warnings: list[str] = field(default_factory=list)
    ai_content_disclosure: str | None = None
    has_ai_images: bool | None = None
    has_ai_generated_text: bool | None = None

    @property
    def top_keywords(self) -> list[tuple[str, float]]:
        return sorted(self.keyword_scores.items(), key=lambda item: item[1], reverse=True)


@dataclass(slots=True)
class CompetitorAnalysis:
    source: str
    page: PageSeoData
    overlap_terms: list[str]
    gap_terms: list[str]
    insights: list[str] = field(default_factory=list)
    ai_compliance: list[str] = field(default_factory=list)


@dataclass(slots=True)
class KeywordOpportunity:
    term: str
    cluster: str
    intent: str
    priority: str
    source: str
    competitor_count: int
    target_score: float
    competitor_score: float
    supporting_terms: list[str]
    rationale: str


@dataclass(slots=True)
class OpportunityScore:
    term: str
    score: float
    label: str
    explanation: str


@dataclass(slots=True)
class ContentGapExplanation:
    competitor_url: str
    page_type: str
    missing_terms: list[str] = field(default_factory=list)
    explanation: str = ""


@dataclass(slots=True)
class PageRecommendation:
    cluster: str
    recommended_page_type: str
    primary_intent: str
    target_terms: list[str] = field(default_factory=list)
    rationale: str = ""


@dataclass(slots=True)
class ClusterBundle:
    cluster: str
    terms: list[str] = field(default_factory=list)
    primary_intent: str = "mixed"
    recommended_page_type: str = "landing"
    page_count: int = 0
    page_types: list[str] = field(default_factory=list)
    supporting_pages: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ContentBriefDraft:
    title: str
    audience: str
    search_intent: str
    primary_keywords: list[str] = field(default_factory=list)
    supporting_keywords: list[str] = field(default_factory=list)
    sections: list[str] = field(default_factory=list)
    internal_link_ideas: list[str] = field(default_factory=list)
    call_to_action: str = ""
    ai_disclosure_recommendation: str = ""


@dataclass(slots=True)
class SerpEntry:
    position: int
    title: str
    url: str
    display_url: str
    snippet: str
    page_type: str = "unknown"


@dataclass(slots=True)
class SearchContext:
    geo: str | None = None
    language: str | None = None
    device: str | None = None
    search_engine: str | None = None


@dataclass(slots=True)
class SearchResult:
    query: str
    provider: str
    generated_at: str
    results: list[SerpEntry]
    primary_results: list[SerpEntry] = field(default_factory=list)
    context: SearchContext = field(default_factory=SearchContext)
    analyzed_pages: list[PageSeoData] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class AnalysisResult:
    target_url: str
    generated_at: str
    niche_hypotheses: list[NicheHypothesis]
    target: PageSeoData
    competitors: list[CompetitorAnalysis]
    seo_core: list[KeywordOpportunity]
    insights: list[str]
    query: str | None = None
    search_result: SearchResult | None = None
    crawled_pages: list[PageSeoData] = field(default_factory=list)
    niche_summary: NicheEvidenceSummary | None = None
    opportunity_scores: list[OpportunityScore] = field(default_factory=list)
    gap_explanations: list[ContentGapExplanation] = field(default_factory=list)
    page_recommendations: list[PageRecommendation] = field(default_factory=list)
    cluster_bundles: list[ClusterBundle] = field(default_factory=list)
    content_brief: ContentBriefDraft | None = None
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

