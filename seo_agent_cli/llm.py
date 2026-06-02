from __future__ import annotations

from abc import ABC, abstractmethod
from collections import defaultdict
from dataclasses import dataclass
import json
import os
from typing import Iterable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .heuristics import infer_cluster
from .models import (
    ClusterBundle,
    CompetitorAnalysis,
    ContentBriefDraft,
    ContentGapExplanation,
    KeywordOpportunity,
    NicheEvidenceSummary,
    NicheHypothesis,
    OpportunityScore,
    PageRecommendation,
    PageSeoData,
)


class LlmError(RuntimeError):
    """Raised when the LLM provider cannot complete an enrichment step."""


PROMPT_BASE_VERSION = "phase3-v3"
DEFAULT_OLLAMA_MODEL = "deepseek-v3.2:cloud"
DEFAULT_OLLAMA_TIMEOUT = 250
MAX_OLLAMA_RETRIES = 2


@dataclass(frozen=True)
class PromptSpec:
    key: str
    version: str
    task: str
    task_rules: tuple[str, ...] = ()
    num_predict: int = 256


PROMPT_SPECS: dict[str, PromptSpec] = {
    "generic": PromptSpec(
        key="generic",
        version=f"{PROMPT_BASE_VERSION}/generic",
        task="Complete the requested SEO analysis task using only the provided payload.",
        task_rules=(
            "Silently verify the response matches the schema before answering.",
            "Prefer short evidence-based phrases over long explanations.",
        ),
        num_predict=256,
    ),
    "summarize_niche": PromptSpec(
        key="summarize_niche",
        version=f"{PROMPT_BASE_VERSION}/summarize_niche",
        task="Summarize the most likely niche for the target page using only the provided evidence.",
        task_rules=(
            "Write exactly 1 concise summary sentence.",
            "Only cite terms already present in hypotheses or target_top_keywords.",
            "Set confidence_band to high, medium, or low.",
            "Return 2 to 5 supporting evidence terms when available.",
        ),
        num_predict=140,
    ),
    "score_opportunities": PromptSpec(
        key="score_opportunities",
        version=f"{PROMPT_BASE_VERSION}/score_opportunities",
        task="Score each SEO opportunity for urgency and business value.",
        task_rules=(
            "Return one item per provided opportunity term when possible.",
            "Preserve each term exactly as it appears in the payload.",
            "Use score values from 0 to 100.",
            "Use only these labels: priority_now, important, watch.",
            "Keep each explanation short and evidence-based.",
        ),
        num_predict=420,
    ),
    "explain_gaps": PromptSpec(
        key="explain_gaps",
        version=f"{PROMPT_BASE_VERSION}/explain_gaps",
        task="Explain the most important content gaps between the target and each competitor.",
        task_rules=(
            "Preserve competitor_url values exactly from the payload.",
            "Use only listed gap_terms; never invent missing terms.",
            "Explain why the missing terms matter in 1 short sentence.",
        ),
        num_predict=280,
    ),
    "recommend_pages": PromptSpec(
        key="recommend_pages",
        version=f"{PROMPT_BASE_VERSION}/recommend_pages",
        task="Recommend the best page type for each keyword cluster.",
        task_rules=(
            "Preserve cluster names exactly from the payload.",
            "Choose a page type aligned with the stated primary_intent.",
            "Return 1 short rationale sentence per cluster.",
        ),
        num_predict=280,
    ),
    "draft_content_brief": PromptSpec(
        key="draft_content_brief",
        version=f"{PROMPT_BASE_VERSION}/draft_content_brief",
        task="Draft a concise SEO content brief for a new or improved page.",
        task_rules=(
            "Make the title specific to the query or primary cluster.",
            "Keep sections as a practical outline with 3 to 6 items.",
            "Keep internal_link_ideas concrete and page-oriented.",
            "Keep the CTA actionable and specific.",
        ),
        num_predict=360,
    ),
}


class LlmProvider(ABC):
    name: str

    @abstractmethod
    def summarize_niche(self, hypotheses: list[NicheHypothesis], target: PageSeoData) -> NicheEvidenceSummary:
        raise NotImplementedError

    @abstractmethod
    def score_opportunities(self, opportunities: list[KeywordOpportunity]) -> list[OpportunityScore]:
        raise NotImplementedError

    @abstractmethod
    def explain_gaps(self, competitors: list[CompetitorAnalysis]) -> list[ContentGapExplanation]:
        raise NotImplementedError

    @abstractmethod
    def recommend_pages(self, bundles: list[ClusterBundle]) -> list[PageRecommendation]:
        raise NotImplementedError

    @abstractmethod
    def draft_content_brief(
        self,
        bundles: list[ClusterBundle],
        *,
        audience: str,
        target: PageSeoData,
        query: str | None = None,
    ) -> ContentBriefDraft:
        raise NotImplementedError


class LocalHeuristicLlmProvider(LlmProvider):
    name = "local"

    def summarize_niche(self, hypotheses: list[NicheHypothesis], target: PageSeoData) -> NicheEvidenceSummary:
        top = hypotheses[0] if hypotheses else NicheHypothesis(name="General website", confidence=0.25, evidence=[])
        confidence_band = "high" if top.confidence >= 0.7 else "medium" if top.confidence >= 0.45 else "low"
        evidence = top.evidence[:5] or [term for term, _ in target.top_keywords[:5]]
        summary = (
            f"The target page most likely operates in '{top.name}', supported by repeated on-page terms such as "
            f"{', '.join(evidence[:4]) or 'limited evidence'}."
        )
        return NicheEvidenceSummary(summary=summary, confidence_band=confidence_band, supporting_evidence=evidence)

    def score_opportunities(self, opportunities: list[KeywordOpportunity]) -> list[OpportunityScore]:
        scored: list[OpportunityScore] = []
        for item in opportunities:
            base = 30.0
            if item.priority == "high":
                base += 35.0
            elif item.priority == "medium":
                base += 20.0
            elif item.priority == "maintain":
                base += 10.0

            base += min(item.competitor_count * 8.0, 24.0)
            base += min(max(item.competitor_score - item.target_score, 0.0), 20.0)
            base += 6.0 if item.intent in {"transactional", "commercial"} else 2.0
            score = round(min(base, 100.0), 1)
            label = "priority_now" if score >= 75 else "important" if score >= 55 else "watch"
            explanation = (
                f"{item.term} scores {score:.1f}/100 because it is marked '{item.priority}', appears across "
                f"{item.competitor_count} competitor pages, and has intent '{item.intent}'."
            )
            scored.append(OpportunityScore(term=item.term, score=score, label=label, explanation=explanation))
        return scored

    def explain_gaps(self, competitors: list[CompetitorAnalysis]) -> list[ContentGapExplanation]:
        explanations: list[ContentGapExplanation] = []
        for competitor in competitors:
            missing = competitor.gap_terms[:6]
            if not missing:
                continue
            explanation = (
                f"This competitor uses a {competitor.page.page_type} page to cover themes the target misses, "
                f"especially {', '.join(missing[:4])}."
            )
            explanations.append(
                ContentGapExplanation(
                    competitor_url=competitor.page.resolved_url,
                    page_type=competitor.page.page_type,
                    missing_terms=missing,
                    explanation=explanation,
                )
            )
        return explanations

    def recommend_pages(self, bundles: list[ClusterBundle]) -> list[PageRecommendation]:
        recommendations: list[PageRecommendation] = []
        for bundle in bundles:
            page_type = infer_page_type(bundle)
            rationale = (
                f"Cluster '{bundle.cluster}' is mostly '{bundle.primary_intent}' intent, so a {page_type} page should "
                f"address terms like {', '.join(bundle.terms[:3])}."
            )
            recommendations.append(
                PageRecommendation(
                    cluster=bundle.cluster,
                    recommended_page_type=page_type,
                    primary_intent=bundle.primary_intent,
                    target_terms=bundle.terms[:6],
                    rationale=rationale,
                )
            )
        return recommendations

    def draft_content_brief(
        self,
        bundles: list[ClusterBundle],
        *,
        audience: str,
        target: PageSeoData,
        query: str | None = None,
    ) -> ContentBriefDraft:
        primary_bundle = bundles[0] if bundles else ClusterBundle(cluster="core", terms=[term for term, _ in target.top_keywords[:5]])
        primary_keywords = primary_bundle.terms[:5]
        supporting_keywords = flatten_terms(bundles[1:3])[:8]
        title_seed = query or " ".join(primary_keywords[:2]) or target.title or "SEO content brief"
        search_intent = primary_bundle.primary_intent
        sections = [
            f"What the user means by '{title_seed}'",
            f"Core comparison points around {', '.join(primary_keywords[:2]) or 'the topic'}",
            "Proof, pricing, and trust signals",
            "FAQs and objection handling",
        ]
        internal_links = [f"Link to page covering '{term}'" for term in (primary_keywords + supporting_keywords)[:4]]
        cta = "Invite the reader to compare options, request a quote, or start a guided next step."
        ai_disclosure = ""
        if target.has_ai_generated_text or target.has_ai_images:
            ai_disclosure = (
                "Ensure AI-generated content complies with Google Search guidelines: "
                "add content creation context, use IPTC DigitalSourceType for AI images, "
                "and disclose automation method to users."
            )
        return ContentBriefDraft(
            title=f"Content brief: {title_seed}",
            audience=audience,
            search_intent=search_intent,
            primary_keywords=primary_keywords,
            supporting_keywords=supporting_keywords,
            sections=sections,
            internal_link_ideas=internal_links,
            call_to_action=cta,
            ai_disclosure_recommendation=ai_disclosure,
        )


class NoopLlmProvider(LlmProvider):
    name = "none"

    def summarize_niche(self, hypotheses: list[NicheHypothesis], target: PageSeoData) -> NicheEvidenceSummary:
        evidence = hypotheses[0].evidence if hypotheses else [term for term, _ in target.top_keywords[:4]]
        return NicheEvidenceSummary(summary="LLM enrichment disabled.", confidence_band="n/a", supporting_evidence=evidence)

    def score_opportunities(self, opportunities: list[KeywordOpportunity]) -> list[OpportunityScore]:
        return [OpportunityScore(term=item.term, score=0.0, label="disabled", explanation="LLM enrichment disabled.") for item in opportunities]

    def explain_gaps(self, competitors: list[CompetitorAnalysis]) -> list[ContentGapExplanation]:
        return [
            ContentGapExplanation(
                competitor_url=item.page.resolved_url,
                page_type=item.page.page_type,
                missing_terms=item.gap_terms[:5],
                explanation="LLM enrichment disabled.",
            )
            for item in competitors
            if item.gap_terms
        ]

    def recommend_pages(self, bundles: list[ClusterBundle]) -> list[PageRecommendation]:
        return [
            PageRecommendation(
                cluster=bundle.cluster,
                recommended_page_type=bundle.recommended_page_type,
                primary_intent=bundle.primary_intent,
                target_terms=bundle.terms[:5],
                rationale="LLM enrichment disabled.",
            )
            for bundle in bundles
        ]

    def draft_content_brief(
        self,
        bundles: list[ClusterBundle],
        *,
        audience: str,
        target: PageSeoData,
        query: str | None = None,
    ) -> ContentBriefDraft:
        ai_disclosure = ""
        if target.has_ai_generated_text or target.has_ai_images:
            ai_disclosure = (
                "Ensure AI-generated content complies with Google Search guidelines: "
                "add content creation context, use IPTC DigitalSourceType for AI images, "
                "and disclose automation method to users."
            )
        del target, query
        return ContentBriefDraft(
            title="Content brief unavailable",
            audience=audience,
            search_intent="n/a",
            call_to_action="LLM enrichment disabled.",
            ai_disclosure_recommendation=ai_disclosure,
        )


class OllamaLlmProvider(LlmProvider):
    name = "ollama"

    def __init__(self, *, host: str | None = None, model: str | None = None, timeout: int = DEFAULT_OLLAMA_TIMEOUT) -> None:
        self.host = (host or os.getenv("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")
        self.model = model or os.getenv("OLLAMA_MODEL") or DEFAULT_OLLAMA_MODEL
        self.timeout = timeout
        self._local = LocalHeuristicLlmProvider()

    def summarize_niche(self, hypotheses: list[NicheHypothesis], target: PageSeoData) -> NicheEvidenceSummary:
        fallback = self._local.summarize_niche(hypotheses, target)
        payload = {
            "hypotheses": [{"name": item.name, "confidence": item.confidence, "evidence": item.evidence} for item in hypotheses[:3]],
            "target_top_keywords": [term for term, _ in target.top_keywords[:8]],
            "page_type": target.page_type,
        }
        response = self._generate_json(
            prompt_key="summarize_niche",
            payload=payload,
            response_contract={
                "type": "object",
                "required_keys": ["summary", "confidence_band", "supporting_evidence"],
                "properties": {
                    "summary": "string",
                    "confidence_band": "one of: high, medium, low",
                    "supporting_evidence": ["string"],
                },
                "rules": [
                    "Use 1 concise summary sentence.",
                    "Only cite terms present in the payload.",
                    "Return 2 to 5 supporting evidence terms when possible.",
                ],
            },
        )
        return NicheEvidenceSummary(
            summary=as_text(response.get("summary"), fallback.summary),
            confidence_band=as_text(response.get("confidence_band"), fallback.confidence_band),
            supporting_evidence=as_str_list(response.get("supporting_evidence"), fallback.supporting_evidence),
        )

    def score_opportunities(self, opportunities: list[KeywordOpportunity]) -> list[OpportunityScore]:
        fallback_items = self._local.score_opportunities(opportunities)
        fallback_map = {item.term: item for item in fallback_items}
        payload = {
            "opportunities": [
                {
                    "term": item.term,
                    "cluster": item.cluster,
                    "intent": item.intent,
                    "priority": item.priority,
                    "competitor_count": item.competitor_count,
                    "target_score": item.target_score,
                    "competitor_score": item.competitor_score,
                }
                for item in opportunities[:25]
            ]
        }
        response = self._generate_json(
            prompt_key="score_opportunities",
            payload=payload,
            response_contract={
                "type": "object",
                "required_keys": ["items"],
                "properties": {
                    "items": [
                        {
                            "term": "string",
                            "score": "number from 0 to 100",
                            "label": "one of: priority_now, important, watch",
                            "explanation": "string",
                        }
                    ]
                },
                "rules": [
                    "Return one item per provided opportunity term when possible.",
                    "Preserve each term exactly as it appears in the payload.",
                    "Keep explanations short and evidence-based.",
                ],
            },
        )
        items = response.get("items") if isinstance(response.get("items"), list) else []
        merged: list[OpportunityScore] = []
        response_map = {as_text(item.get("term"), ""): item for item in items if isinstance(item, dict)}
        for opportunity in opportunities:
            fallback = fallback_map[opportunity.term]
            candidate = response_map.get(opportunity.term, {})
            merged.append(
                OpportunityScore(
                    term=opportunity.term,
                    score=as_float(candidate.get("score"), fallback.score),
                    label=as_text(candidate.get("label"), fallback.label),
                    explanation=as_text(candidate.get("explanation"), fallback.explanation),
                )
            )
        return merged

    def explain_gaps(self, competitors: list[CompetitorAnalysis]) -> list[ContentGapExplanation]:
        fallback_items = self._local.explain_gaps(competitors)
        payload = {
            "competitors": [
                {
                    "competitor_url": item.page.resolved_url,
                    "page_type": item.page.page_type,
                    "gap_terms": item.gap_terms[:6],
                }
                for item in competitors
                if item.gap_terms
            ]
        }
        response = self._generate_json(
            prompt_key="explain_gaps",
            payload=payload,
            response_contract={
                "type": "object",
                "required_keys": ["items"],
                "properties": {
                    "items": [
                        {
                            "competitor_url": "string",
                            "page_type": "string",
                            "missing_terms": ["string"],
                            "explanation": "string",
                        }
                    ]
                },
                "rules": [
                    "Preserve competitor_url values exactly from the payload.",
                    "Use only listed gap_terms; do not invent missing terms.",
                    "Explain why the missing terms matter in 1 short sentence.",
                ],
            },
        )
        items = response.get("items") if isinstance(response.get("items"), list) else []
        response_map = {as_text(item.get("competitor_url"), ""): item for item in items if isinstance(item, dict)}
        merged: list[ContentGapExplanation] = []
        for fallback in fallback_items:
            candidate = response_map.get(fallback.competitor_url, {})
            merged.append(
                ContentGapExplanation(
                    competitor_url=fallback.competitor_url,
                    page_type=as_text(candidate.get("page_type"), fallback.page_type),
                    missing_terms=as_str_list(candidate.get("missing_terms"), fallback.missing_terms),
                    explanation=as_text(candidate.get("explanation"), fallback.explanation),
                )
            )
        return merged

    def recommend_pages(self, bundles: list[ClusterBundle]) -> list[PageRecommendation]:
        fallback_items = self._local.recommend_pages(bundles)
        fallback_map = {item.cluster: item for item in fallback_items}
        payload = {
            "bundles": [
                {
                    "cluster": item.cluster,
                    "terms": item.terms[:8],
                    "primary_intent": item.primary_intent,
                    "recommended_page_type": item.recommended_page_type,
                }
                for item in bundles
            ]
        }
        response = self._generate_json(
            prompt_key="recommend_pages",
            payload=payload,
            response_contract={
                "type": "object",
                "required_keys": ["items"],
                "properties": {
                    "items": [
                        {
                            "cluster": "string",
                            "recommended_page_type": "string",
                            "primary_intent": "string",
                            "target_terms": ["string"],
                            "rationale": "string",
                        }
                    ]
                },
                "rules": [
                    "Preserve cluster names exactly from the payload.",
                    "Choose a page type aligned with the stated primary_intent.",
                    "Return 1 short rationale sentence per cluster.",
                ],
            },
        )
        items = response.get("items") if isinstance(response.get("items"), list) else []
        response_map = {as_text(item.get("cluster"), ""): item for item in items if isinstance(item, dict)}
        merged: list[PageRecommendation] = []
        for bundle in bundles:
            fallback = fallback_map[bundle.cluster]
            candidate = response_map.get(bundle.cluster, {})
            merged.append(
                PageRecommendation(
                    cluster=bundle.cluster,
                    recommended_page_type=as_text(candidate.get("recommended_page_type"), fallback.recommended_page_type),
                    primary_intent=as_text(candidate.get("primary_intent"), fallback.primary_intent),
                    target_terms=as_str_list(candidate.get("target_terms"), fallback.target_terms),
                    rationale=as_text(candidate.get("rationale"), fallback.rationale),
                )
            )
        return merged

    def draft_content_brief(
        self,
        bundles: list[ClusterBundle],
        *,
        audience: str,
        target: PageSeoData,
        query: str | None = None,
    ) -> ContentBriefDraft:
        fallback = self._local.draft_content_brief(bundles, audience=audience, target=target, query=query)
        ai_image_signal = "AI image detected" if target.has_ai_images else ""
        ai_text_signal = "AI text generated" if target.has_ai_generated_text else ""
        payload = {
            "audience": audience,
            "query": query,
            "page_type": target.page_type,
            "ai_signals": ai_image_signal or ai_text_signal,
            "bundles": [
                {
                    "cluster": item.cluster,
                    "terms": item.terms[:8],
                    "primary_intent": item.primary_intent,
                }
                for item in bundles[:5]
            ],
        }
        response = self._generate_json(
            prompt_key="draft_content_brief",
            payload=payload,
            response_contract={
                "type": "object",
                "required_keys": [
                    "title",
                    "audience",
                    "search_intent",
                    "primary_keywords",
                    "supporting_keywords",
                    "sections",
                    "internal_link_ideas",
                    "call_to_action",
                    "ai_disclosure_recommendation",
                ],
                "properties": {
                    "title": "string",
                    "audience": "string",
                    "search_intent": "string",
                    "primary_keywords": ["string"],
                    "supporting_keywords": ["string"],
                    "sections": ["string"],
                    "internal_link_ideas": ["string"],
                    "call_to_action": "string",
                    "ai_disclosure_recommendation": "string",
                },
                "rules": [
                    "Make the title specific to the query or primary cluster.",
                    "Return 3 to 6 sections ordered as a practical outline.",
                    "Keep internal_link_ideas concrete and page-oriented.",
                    "Include AI disclosure recommendation when AI signals are present.",
                ],
            },
        )
        return ContentBriefDraft(
            title=as_text(response.get("title"), fallback.title),
            audience=as_text(response.get("audience"), fallback.audience),
            search_intent=as_text(response.get("search_intent"), fallback.search_intent),
            primary_keywords=as_str_list(response.get("primary_keywords"), fallback.primary_keywords),
            supporting_keywords=as_str_list(response.get("supporting_keywords"), fallback.supporting_keywords),
            sections=as_str_list(response.get("sections"), fallback.sections),
            internal_link_ideas=as_str_list(response.get("internal_link_ideas"), fallback.internal_link_ideas),
            call_to_action=as_text(response.get("call_to_action"), fallback.call_to_action),
            ai_disclosure_recommendation=as_text(response.get("ai_disclosure_recommendation"), fallback.ai_disclosure_recommendation),
        )

    def _generate_json(self, *, prompt_key: str, payload: dict, response_contract: dict | None = None) -> dict:
        prompt_spec = resolve_prompt_spec(prompt_key)
        last_error: LlmError | None = None
        for attempt in range(MAX_OLLAMA_RETRIES):
            prompt = build_prompt(
                prompt_key=prompt_key,
                payload=payload,
                response_contract=response_contract,
                retry_reason=last_error.args[0] if attempt and last_error else None,
            )
            request = Request(
                f"{self.host}/api/generate",
                data=json.dumps(
                    {
                        "model": self.model,
                        "prompt": prompt,
                        "stream": False,
                        "format": "json",
                        "think": False,
                        "options": {
                            "temperature": 0.1,
                            "num_predict": estimate_num_predict(prompt_spec.key, payload, prompt_spec=prompt_spec, attempt=attempt),
                        },
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    raw = json.loads(response.read().decode("utf-8", errors="replace"))
            except HTTPError as exc:
                raise LlmError(f"Ollama HTTP error: {exc.code}") from exc
            except URLError as exc:
                raise LlmError(f"Ollama network error: {exc.reason}") from exc
            except TimeoutError as exc:
                raise LlmError("Ollama request timed out.") from exc
            except OSError as exc:
                raise LlmError(f"Ollama transport error: {exc}") from exc
            except json.JSONDecodeError as exc:
                raise LlmError("Ollama returned invalid JSON envelope.") from exc

            content = raw.get("response")
            if not isinstance(content, str) or not content.strip():
                if isinstance(raw.get("thinking"), str) and raw.get("thinking").strip():
                    last_error = LlmError(
                        "Ollama returned an empty response payload after reasoning tokens were consumed. "
                        "Retry with thinking disabled or a higher output budget."
                    )
                else:
                    last_error = LlmError("Ollama returned an empty response payload.")
                continue
            try:
                parsed = parse_structured_json(content)
            except LlmError as exc:
                last_error = exc
                continue
            if not isinstance(parsed, dict):
                last_error = LlmError("Ollama returned a non-object JSON payload.")
                continue
            return parsed

        raise last_error or LlmError("Ollama returned invalid structured JSON content.")


def create_llm_provider(
    provider_name: str = "local",
    *,
    host: str | None = None,
    model: str | None = None,
    timeout: int = DEFAULT_OLLAMA_TIMEOUT,
) -> LlmProvider:
    normalized = provider_name.lower()
    if normalized == "local":
        return LocalHeuristicLlmProvider()
    if normalized == "none":
        return NoopLlmProvider()
    if normalized == "ollama":
        return OllamaLlmProvider(host=host, model=model, timeout=timeout)
    raise LlmError(f"Unsupported LLM provider: {provider_name}")


def build_prompt(
    *,
    payload: dict,
    response_contract: dict | None = None,
    prompt_key: str | None = None,
    task: str | None = None,
    retry_reason: str | None = None,
) -> str:
    prompt_spec = resolve_prompt_spec(prompt_key, task=task)
    contract = response_contract or {"type": "object"}
    prompt_lines = [
        "You are an SEO analysis assistant producing structured data for a CLI pipeline.",
        f"Prompt key: {prompt_spec.key}.",
        f"Prompt version: {prompt_spec.version}.",
        "Return exactly one valid JSON object.",
        "Do not use markdown, code fences, commentary, headings, or prose outside the JSON object.",
        "Use only the facts present in the payload. Do not invent URLs, terms, metrics, competitor names, or unsupported claims.",
        "Preserve identifiers and string values from the payload exactly when you reuse them.",
        "If a value is missing, use an empty string or empty array that still matches the schema. Never return null.",
        "Silently self-check the JSON before answering: all required keys must exist and types must match the contract.",
        "Never rename schema keys. If a required field is unavailable, still include that key with an empty string or empty array.",
        "Keep explanations concise, specific, and SEO-oriented.",
        f"Task: {prompt_spec.task}",
    ]
    if retry_reason:
        prompt_lines.append(f"Retry instruction: the previous reply failed validation ({retry_reason}). Return only repaired JSON that matches the contract exactly.")
    if prompt_spec.task_rules:
        prompt_lines.append("Task rules:")
        prompt_lines.extend(f"- {rule}" for rule in prompt_spec.task_rules)
    prompt_lines.extend(
        [
            f"Response contract: {json.dumps(contract, ensure_ascii=False)}",
            f"Payload: {json.dumps(payload, ensure_ascii=False)}",
        ]
    )
    return "\n".join(prompt_lines)


def resolve_prompt_spec(prompt_key: str | None = None, *, task: str | None = None) -> PromptSpec:
    if prompt_key and prompt_key in PROMPT_SPECS:
        return PROMPT_SPECS[prompt_key]
    return PromptSpec(
        key=prompt_key or "generic",
        version=f"{PROMPT_BASE_VERSION}/{prompt_key or 'generic'}",
        task=task or PROMPT_SPECS["generic"].task,
        task_rules=PROMPT_SPECS["generic"].task_rules,
        num_predict=PROMPT_SPECS["generic"].num_predict,
    )


def estimate_num_predict(prompt_key: str, payload: dict, *, prompt_spec: PromptSpec, attempt: int = 0) -> int:
    base = prompt_spec.num_predict
    if prompt_key == "score_opportunities":
        base = max(base, 120 + len(as_list(payload.get("opportunities"))) * 70)
    elif prompt_key == "explain_gaps":
        base = max(base, 120 + len(as_list(payload.get("competitors"))) * 80)
    elif prompt_key == "recommend_pages":
        base = max(base, 120 + len(as_list(payload.get("bundles"))) * 60)
    elif prompt_key == "draft_content_brief":
        base = max(base, 420 + len(as_list(payload.get("bundles"))) * 30)
    elif prompt_key == "summarize_niche":
        base = max(base, 180)
    if attempt:
        base = int(base * 1.5)
    return min(base, 1600)


def parse_structured_json(content: str) -> dict:
    decoder = json.JSONDecoder()
    candidates = [content.strip()]
    stripped_fence = strip_code_fence(content)
    if stripped_fence != content:
        candidates.append(stripped_fence.strip())

    for candidate in candidates:
        parsed = try_decode_json_object(candidate, decoder)
        if parsed is not None:
            return parsed

        brace_index = candidate.find("{")
        if brace_index >= 0:
            parsed = try_decode_json_object(candidate[brace_index:], decoder)
            if parsed is not None:
                return parsed

    raise LlmError("Ollama returned invalid structured JSON content.")


def try_decode_json_object(candidate: str, decoder: json.JSONDecoder) -> dict | None:
    if not candidate:
        return None
    try:
        parsed, _ = decoder.raw_decode(candidate)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def strip_code_fence(content: str) -> str:
    stripped = content.strip()
    if not stripped.startswith("```"):
        return content

    lines = stripped.splitlines()
    if len(lines) >= 2 and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1])
    return content


def as_text(value: object, fallback: str) -> str:
    return value if isinstance(value, str) and value.strip() else fallback


def as_float(value: object, fallback: float) -> float:
    if isinstance(value, (int, float)):
        return round(float(value), 1)
    return fallback


def as_str_list(value: object, fallback: list[str]) -> list[str]:
    if isinstance(value, list):
        collected = [item.strip() for item in value if isinstance(item, str) and item.strip()]
        return collected or fallback
    return fallback


def as_list(value: object) -> list[object]:
    return value if isinstance(value, list) else []


def build_cluster_bundles(
    opportunities: list[KeywordOpportunity],
    pages: list[PageSeoData] | None = None,
    limit: int = 5,
    page_limit: int = 3,
) -> list[ClusterBundle]:
    grouped: dict[str, list[KeywordOpportunity]] = defaultdict(list)
    for item in opportunities:
        grouped[item.cluster].append(item)

    coverage = build_cluster_coverage(grouped.keys(), pages or [], page_limit=page_limit)

    bundles: list[ClusterBundle] = []
    for cluster, items in grouped.items():
        items.sort(key=lambda item: ({"high": 0, "medium": 1, "maintain": 2, "low": 3}.get(item.priority, 4), -item.competitor_count, item.term))
        primary_intent = dominant_value([item.intent for item in items])
        cluster_coverage = coverage.get(cluster, {})
        bundle = ClusterBundle(
            cluster=cluster,
            terms=[item.term for item in items[:8]],
            primary_intent=primary_intent,
            recommended_page_type=infer_page_type_from_intent(primary_intent),
            page_count=cluster_coverage.get("page_count", 0),
            page_types=cluster_coverage.get("page_types", []),
            supporting_pages=cluster_coverage.get("supporting_pages", []),
        )
        bundles.append(bundle)

    bundles.sort(key=lambda bundle: (bundle.recommended_page_type != "landing", bundle.cluster))
    return bundles[:limit]


def build_cluster_coverage(
    clusters: Iterable[str],
    pages: list[PageSeoData],
    *,
    page_limit: int,
) -> dict[str, dict[str, object]]:
    cluster_names = set(clusters)
    coverage: dict[str, dict[str, object]] = {
        cluster: {"page_count": 0, "page_types": [], "supporting_pages": []}
        for cluster in cluster_names
    }
    if not cluster_names or not pages:
        return coverage

    for page in pages:
        matched_clusters = {cluster for term in page.keyword_scores if (cluster := infer_cluster(term)) in cluster_names}
        for cluster in matched_clusters:
            supporting_pages = coverage[cluster]["supporting_pages"]
            if page.resolved_url not in supporting_pages:
                supporting_pages.append(page.resolved_url)

    for cluster in cluster_names:
        supporting_pages = coverage[cluster]["supporting_pages"]
        page_type_counts: dict[str, int] = defaultdict(int)
        for page in pages:
            if page.resolved_url in supporting_pages:
                page_type_counts[page.page_type] += 1
        coverage[cluster]["page_count"] = len(supporting_pages)
        coverage[cluster]["page_types"] = [
            page_type for page_type, _ in sorted(page_type_counts.items(), key=lambda item: (-item[1], item[0]))
        ]
        coverage[cluster]["supporting_pages"] = supporting_pages[:page_limit]

    return coverage


def dominant_value(values: list[str]) -> str:
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))[0][0] if counts else "mixed"


def infer_page_type(bundle: ClusterBundle) -> str:
    return infer_page_type_from_intent(bundle.primary_intent)


def infer_page_type_from_intent(intent: str) -> str:
    if intent == "transactional":
        return "product"
    if intent == "commercial":
        return "listing"
    if intent == "informational":
        return "guide"
    return "landing"


def flatten_terms(bundles: list[ClusterBundle]) -> list[str]:
    terms: list[str] = []
    for bundle in bundles:
        terms.extend(bundle.terms)
    seen: set[str] = set()
    unique: list[str] = []
    for term in terms:
        if term in seen:
            continue
        seen.add(term)
        unique.append(term)
    return unique

