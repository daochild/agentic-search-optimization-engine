from __future__ import annotations

from collections import Counter
from urllib.parse import urlparse

from .models import KeywordOpportunity, NicheHypothesis, PageSeoData

NICHE_RULES = {
    "Digital marketing and SEO": {"seo", "keyword", "keywords", "traffic", "content", "marketing", "agency", "ranking"},
    "DeFi and crypto analytics": {
        "defi",
        "crypto",
        "tvl",
        "total value locked",
        "protocol",
        "protocols",
        "chain",
        "chains",
        "stablecoin",
        "stablecoins",
        "yield",
        "yields",
        "revenue",
        "fees",
        "earnings",
        "dex",
        "dexs",
        "bridge",
        "bridges",
        "token",
        "tokens",
        "blockchain",
        "liquidity",
        "analytics",
        "dashboard",
    },
    "Software and SaaS": {"software", "saas", "platform", "automation", "workflow", "analytics", "api", "dashboard"},
    "E-commerce and online retail": {"shop", "store", "buy", "price", "pricing", "cart", "delivery", "catalog"},
    "Healthcare and clinics": {"clinic", "doctor", "health", "dental", "patient", "treatment", "care", "medical"},
    "Finance and consulting": {"finance", "accounting", "tax", "audit", "consulting", "advisory", "investment", "legal"},
    "Education and learning": {"course", "training", "academy", "learn", "education", "lesson", "school", "program"},
}

NICHE_PRIORITY = {
    "Digital marketing and SEO": 1.0,
    "DeFi and crypto analytics": 1.3,
    "Software and SaaS": 0.85,
    "E-commerce and online retail": 1.0,
    "Healthcare and clinics": 1.0,
    "Finance and consulting": 1.0,
    "Education and learning": 1.0,
}

GENERIC_NICHES = {"Software and SaaS"}
SPECIALIZED_NICHE_TOKENS = {
    "defi",
    "crypto",
    "tvl",
    "total value locked",
    "stablecoin",
    "stablecoins",
    "yield",
    "yields",
    "fees",
    "revenue",
    "earnings",
    "protocol",
    "protocols",
    "chain",
    "chains",
    "dex",
    "dexs",
    "bridge",
    "bridges",
    "blockchain",
    "liquidity",
    "token",
    "tokens",
}

TRANSACTIONAL_MARKERS = {"buy", "price", "pricing", "service", "services", "hire", "cost", "demo", "trial", "agency"}
COMMERCIAL_MARKERS = {"best", "top", "compare", "comparison", "review", "reviews", "alternative", "alternatives", "vs"}
INFORMATIONAL_MARKERS = {"how", "guide", "what", "tips", "checklist", "examples", "template", "learn"}

PAGE_TYPE_PATTERNS = {
    "search_results": {"search", "results", "filter", "catalog search"},
    "product": {"product", "buy", "price", "pricing", "cart", "checkout"},
    "listing": {"catalog", "list", "listing", "cars", "used", "inventory", "offers"},
    "service": {"service", "services", "agency", "consulting", "solution", "solutions"},
    "blog": {"blog", "article", "news", "post"},
    "guide": {"guide", "how", "tips", "checklist", "tutorial"},
    "homepage": {"home", "homepage"},
}


def infer_niche_hypotheses(keyword_scores: dict[str, float], limit: int = 3) -> list[NicheHypothesis]:
    lowered_terms = {term.lower(): score for term, score in keyword_scores.items()}
    scored: list[NicheHypothesis] = []
    specialized_signal = specialized_niche_signal(lowered_terms)

    for niche, markers in NICHE_RULES.items():
        evidence = [term for term in lowered_terms if term in markers]
        if not evidence:
            continue
        raw_score = sum(lowered_terms[term] for term in evidence)
        weighted_score = raw_score * NICHE_PRIORITY.get(niche, 1.0)
        if niche in GENERIC_NICHES and specialized_signal >= 20:
            weighted_score *= 0.6
        confidence = min(0.95, round(0.2 + weighted_score / 120 + min(len(evidence) * 0.04, 0.2), 2))
        scored.append(NicheHypothesis(name=niche, confidence=confidence, evidence=top_evidence_terms(evidence, lowered_terms)))

    if not scored:
        top_terms = [term for term, _ in sorted(lowered_terms.items(), key=lambda item: item[1], reverse=True)[:5]]
        generic_name = "Focused on " + ", ".join(top_terms[:3]) if top_terms else "General business website"
        scored.append(NicheHypothesis(name=generic_name, confidence=0.35, evidence=top_terms[:5]))

    top_terms = [term for term, _ in sorted(lowered_terms.items(), key=lambda item: item[1], reverse=True)[:6]]
    if top_terms:
        scored.append(NicheHypothesis(name="Keyword-led niche hypothesis", confidence=0.3, evidence=top_terms))

    unique: list[NicheHypothesis] = []
    seen: set[str] = set()
    for hypothesis in sorted(scored, key=lambda item: item.confidence, reverse=True):
        if hypothesis.name in seen:
            continue
        seen.add(hypothesis.name)
        unique.append(hypothesis)
        if len(unique) >= limit:
            break
    return unique


def top_evidence_terms(evidence: list[str], lowered_terms: dict[str, float], limit: int = 5) -> list[str]:
    ranked = sorted(evidence, key=lambda term: (-lowered_terms.get(term, 0.0), term))
    return ranked[:limit]


def specialized_niche_signal(lowered_terms: dict[str, float]) -> float:
    return sum(score for term, score in lowered_terms.items() if term in SPECIALIZED_NICHE_TOKENS)


def build_page_insights(page: PageSeoData) -> list[str]:
    insights: list[str] = []
    title_length = len(page.title.strip())
    if title_length == 0:
        insights.append("Missing <title> tag content on the analyzed page.")
    elif title_length < 30:
        insights.append("Title is short; expand it toward 30-60 characters with a stronger core keyword.")
    elif title_length > 65:
        insights.append("Title is long; trim it closer to 60 characters to reduce SERP truncation.")

    description_length = len(page.meta_description.strip())
    if description_length == 0:
        insights.append("Missing meta description; add a concise summary with the primary query cluster.")
    elif description_length < 80:
        insights.append("Meta description is short; strengthen CTR with a benefit-led description around 120-155 characters.")

    if not page.headings:
        insights.append("No headings detected; add a clear H1 and supporting H2 sections.")
    if page.robots_txt_found is False:
        insights.append("robots.txt is missing or unreachable; publish one to guide crawlers.")
    if page.sitemap_found is False:
        insights.append("sitemap.xml is missing or unreachable; add one for better indexation discovery.")
    if len(page.keyword_scores) < 10:
        insights.append("Low keyword surface detected; enrich the page with deeper topical coverage and long-tail variants.")
    if page.page_type == "homepage":
        insights.append("The analyzed page looks like a homepage; a landing page tailored to the target query may rank better.")

    if page.ai_content_disclosure:
        insights.append(f"AI content disclosure found: {page.ai_content_disclosure}")
    if page.has_ai_images is True:
        insights.append("AI-generated images detected; ensure IPTC DigitalSourceType metadata is set to TrainedAlgorithmicMedia.")
    if page.has_ai_generated_text is True:
        insights.append("AI-generated text detected; consider adding content creation context for users.")

    return insights


def build_competitor_insights(overlap_terms: list[str], gap_terms: list[str], page: PageSeoData | None = None) -> list[str]:
    insights: list[str] = []
    if gap_terms:
        insights.append("Competitors cover terms the target page misses: " + ", ".join(gap_terms[:5]))
    if overlap_terms:
        insights.append("Shared market language detected: " + ", ".join(overlap_terms[:5]))
    if not overlap_terms and gap_terms:
        insights.append("The target positioning appears differentiated; validate whether this is intentional or a visibility gap.")

    if page and page.ai_content_disclosure:
        insights.append(f"AI content disclosure: {page.ai_content_disclosure}")

    if page and page.has_ai_images is True:
        insights.append("AI image detection: Ensure IPTC DigitalSourceType=TrainedAlgorithmicMedia metadata is present.")

    if page and page.has_ai_generated_text is True:
        insights.append("AI text detection: Consider adding content creation context per Google's guidelines.")

    return insights


def build_crawl_insights(crawled_pages: list[PageSeoData]) -> list[str]:
    if not crawled_pages:
        return []
    page_types = Counter(page.page_type for page in crawled_pages)
    dominant = ", ".join(f"{page_type}:{count}" for page_type, count in page_types.most_common(3))
    return [f"Crawl sample analyzed {len(crawled_pages)} internal pages. Dominant page types: {dominant}."]


def build_keyword_opportunities(target: PageSeoData, competitors: list[PageSeoData], max_terms: int = 25) -> list[KeywordOpportunity]:
    target_scores = target.keyword_scores
    competitor_presence: Counter[str] = Counter()
    competitor_scores: Counter[str] = Counter()
    for competitor in competitors:
        for term, score in competitor.keyword_scores.items():
            competitor_scores[term] += score
        for term in competitor.keyword_scores:
            competitor_presence[term] += 1

    brand_terms = extract_brand_terms(target.resolved_url)
    for competitor in competitors:
        brand_terms.update(extract_brand_terms(competitor.resolved_url))

    candidate_terms = set(target_scores) | set(competitor_scores)
    opportunities: list[KeywordOpportunity] = []
    for term in candidate_terms:
        if should_skip_term(term, brand_terms):
            continue
        target_score = target_scores.get(term, 0.0)
        comp_score = competitor_scores.get(term, 0.0)
        comp_count = competitor_presence.get(term, 0)
        if target_score <= 0 and comp_count == 0:
            continue
        source = determine_source(target_score, comp_count)
        opportunities.append(
            KeywordOpportunity(
                term=term,
                cluster=infer_cluster(term),
                intent=infer_intent(term),
                priority=determine_priority(target_score, comp_score, comp_count),
                source=source,
                competitor_count=comp_count,
                target_score=round(target_score, 2),
                competitor_score=round(comp_score, 2),
                supporting_terms=find_supporting_terms(term, candidate_terms),
                rationale=build_rationale(term, target_score, comp_score, comp_count, source),
            )
        )

    opportunities.sort(
        key=lambda item: (
            priority_rank(item.priority),
            -item.competitor_count,
            -(item.competitor_score - item.target_score),
            item.term,
        )
    )
    return opportunities[:max_terms]


def extract_brand_terms(url: str) -> set[str]:
    parsed = urlparse(url)
    host = parsed.netloc or parsed.path
    raw_parts = [part for part in host.replace("www.", "").replace(".", "-").split("-") if part]
    return {part.lower() for part in raw_parts if len(part) > 2}


def should_skip_term(term: str, brand_terms: set[str]) -> bool:
    return any(token in brand_terms for token in term.split())


def determine_source(target_score: float, comp_count: int) -> str:
    if target_score == 0 and comp_count > 0:
        return "competitor_gap"
    if target_score > 0 and comp_count > 0:
        return "shared_market"
    return "target_existing"


def determine_priority(target_score: float, competitor_score: float, competitor_count: int) -> str:
    gap = competitor_score - target_score
    if competitor_count >= 2 and gap >= 6:
        return "high"
    if competitor_count >= 1 and gap >= 2:
        return "medium"
    if target_score > 0:
        return "maintain"
    return "low"


def priority_rank(priority: str) -> int:
    return {"high": 0, "medium": 1, "maintain": 2, "low": 3}.get(priority, 4)


def infer_intent(term: str) -> str:
    tokens = set(term.split())
    if tokens & TRANSACTIONAL_MARKERS:
        return "transactional"
    if tokens & COMMERCIAL_MARKERS:
        return "commercial"
    if tokens & INFORMATIONAL_MARKERS:
        return "informational"
    return "mixed"


def normalize_root(token: str) -> str:
    for suffix in ("ing", "tion", "ions", "ers", "er", "ies", "es", "s", "ая", "ий", "ый", "ой", "ов", "ев", "ам", "ях", "ах", "ы", "и", "а", "я"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            return token[: -len(suffix)]
    return token


def infer_cluster(term: str) -> str:
    return normalize_root(term.split()[0])


def find_supporting_terms(term: str, candidates: set[str], limit: int = 3) -> list[str]:
    root = infer_cluster(term)
    related = [candidate for candidate in candidates if candidate != term and infer_cluster(candidate) == root]
    related.sort(key=lambda candidate: (len(candidate.split()), candidate))
    return related[:limit]


def build_rationale(term: str, target_score: float, competitor_score: float, competitor_count: int, source: str) -> str:
    if source == "competitor_gap":
        return f"'{term}' appears on {competitor_count} competitor pages but is absent on the target page."
    if source == "shared_market":
        return f"'{term}' is relevant to both the target and competitors; strengthen coverage to defend visibility."
    return f"'{term}' is already present on the target page; maintain and expand supporting coverage."


def classify_page_type(url: str, title: str = "", snippet: str = "", headings: list[str] | None = None) -> str:
    parsed = urlparse(url)
    path = parsed.path.lower().strip("/")
    tail = path.split("/")[-1] if path else ""
    tokens = set(part for part in tail.replace("-", "/").replace("_", "/").split("/") if part)
    text_tokens = set((title + " " + snippet + " " + " ".join(headings or [])).lower().split())

    if not path:
        return "homepage"
    if "search" in tokens or "result" in tokens or "results" in tokens:
        return "search_results"
    if any(token in tokens or token in text_tokens for token in PAGE_TYPE_PATTERNS["product"]):
        return "product"
    if any(token in tokens or token in text_tokens for token in PAGE_TYPE_PATTERNS["listing"]):
        return "listing"
    if any(token in tokens or token in text_tokens for token in PAGE_TYPE_PATTERNS["service"]):
        return "service"
    if any(token in tokens or token in text_tokens for token in PAGE_TYPE_PATTERNS["blog"]):
        return "blog"
    if any(token in tokens or token in text_tokens for token in PAGE_TYPE_PATTERNS["guide"]):
        return "guide"
    return "landing"


