from __future__ import annotations

import csv
from datetime import datetime
import io
import json
import re
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .models import AnalysisResult, SearchResult


DEFAULT_DATA_DIR = Path("data")



def render_analysis(result: AnalysisResult, output_format: str = "text") -> str:
    if output_format == "json":
        return json.dumps(to_builtin(result), ensure_ascii=False, indent=2)
    return render_text(result)


def render_search_result(result: SearchResult, output_format: str = "text") -> str:
    if output_format == "json":
        return json.dumps(to_builtin(result), ensure_ascii=False, indent=2)
    return render_search_text(result)


def render_analysis_markdown(result: AnalysisResult) -> str:
    lines: list[str] = []
    lines.append(f"# SEO analysis for `{result.target_url}`")
    lines.append("")
    lines.append(f"- Generated at: `{result.generated_at}`")
    lines.append(f"- Target page type: `{result.target.page_type}`")
    lines.append("")
    lines.append("## Niche hypotheses")
    for hypothesis in result.niche_hypotheses:
        evidence = ", ".join(hypothesis.evidence) if hypothesis.evidence else "n/a"
        lines.append(f"- **{hypothesis.name}** (`{hypothesis.confidence:.2f}`) — evidence: {evidence}")
    if result.niche_summary:
        lines.append(f"- Summary: {result.niche_summary.summary}")
        lines.append(f"- Confidence band: `{result.niche_summary.confidence_band}`")
    lines.append("")
    lines.append("## SEO core")
    if result.seo_core:
        lines.append("| Term | Cluster | Intent | Priority | Source | Competitors | Target score | Competitor score |")
        lines.append("| --- | --- | --- | --- | --- | ---: | ---: | ---: |")
        for item in result.seo_core:
            lines.append(
                f"| {item.term} | {item.cluster} | {item.intent} | {item.priority} | {item.source} | "
                f"{item.competitor_count} | {item.target_score:.1f} | {item.competitor_score:.1f} |"
            )
    else:
        lines.append("- No keyword opportunities were generated.")
    if result.cluster_bundles:
        lines.append("")
        lines.append("## Cluster bundles")
        lines.append("| Cluster | Terms | Intent | Recommended page | Site pages | Observed page types |")
        lines.append("| --- | --- | --- | --- | ---: | --- |")
        for bundle in result.cluster_bundles:
            page_types = ", ".join(bundle.page_types) if bundle.page_types else "n/a"
            lines.append(
                f"| {bundle.cluster} | {', '.join(bundle.terms[:4]) or 'n/a'} | {bundle.primary_intent} | "
                f"{bundle.recommended_page_type} | {bundle.page_count} | {page_types} |"
            )
    if result.content_brief:
        lines.append("")
        lines.append("## Content brief")
        lines.append(f"- Title: **{result.content_brief.title}**")
        lines.append(f"- Audience: {result.content_brief.audience}")
        lines.append(f"- Search intent: {result.content_brief.search_intent}")
        for section in result.content_brief.sections:
            lines.append(f"- Section: {section}")
    if result.warnings:
        lines.append("")
        lines.append("## Warnings")
        lines.extend(f"- {warning}" for warning in result.warnings)
    return "\n".join(lines)


def render_search_markdown(result: SearchResult) -> str:
    lines: list[str] = []
    lines.append(f"# Search results for `{result.query}`")
    lines.append("")
    lines.append(f"- Provider: `{result.provider}`")
    lines.append(f"- Generated at: `{result.generated_at}`")
    lines.append("")
    lines.append("| Position | Title | URL | Page type |")
    lines.append("| ---: | --- | --- | --- |")
    for entry in result.results:
        lines.append(f"| {entry.position} | {entry.title} | {entry.url} | {entry.page_type} |")
    if result.warnings:
        lines.append("")
        lines.append("## Warnings")
        lines.extend(f"- {warning}" for warning in result.warnings)
    return "\n".join(lines)


def render_analysis_csv(result: AnalysisResult) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "term",
            "cluster",
            "intent",
            "priority",
            "source",
            "competitor_count",
            "target_score",
            "competitor_score",
            "supporting_terms",
            "rationale",
            "llm_score",
            "llm_label",
            "llm_explanation",
        ]
    )
    score_map = {item.term: item for item in result.opportunity_scores}
    for item in result.seo_core:
        score = score_map.get(item.term)
        writer.writerow(
            [
                item.term,
                item.cluster,
                item.intent,
                item.priority,
                item.source,
                item.competitor_count,
                item.target_score,
                item.competitor_score,
                "; ".join(item.supporting_terms),
                item.rationale,
                score.score if score else "",
                score.label if score else "",
                score.explanation if score else "",
            ]
        )
    return buffer.getvalue()


def render_search_csv(result: SearchResult) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["position", "title", "url", "display_url", "snippet", "page_type", "is_primary"])
    primary_urls = {item.url for item in result.primary_results}
    for entry in result.results:
        writer.writerow(
            [
                entry.position,
                entry.title,
                entry.url,
                entry.display_url,
                entry.snippet,
                entry.page_type,
                entry.url in primary_urls,
            ]
        )
    return buffer.getvalue()



def write_output(content: str, output_path: str | None) -> None:
    if not output_path:
        return
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content + ("\n" if not content.endswith("\n") else ""), encoding="utf-8")


def default_analysis_output_path(
    result: AnalysisResult,
    *,
    output_format: str,
    root_dir: str | Path = DEFAULT_DATA_DIR,
) -> str:
    slug = derive_report_slug(result.target_url, fallback="website")
    return str(Path(root_dir) / build_report_filename(slug=slug, report_kind="analysis", generated_at=result.generated_at, output_format=output_format))


def default_search_output_path(
    result: SearchResult,
    *,
    output_format: str,
    root_dir: str | Path = DEFAULT_DATA_DIR,
) -> str:
    lead_source = next((item.url for item in result.primary_results), None) or next((item.url for item in result.results), None) or result.query
    slug = derive_report_slug(lead_source, fallback=result.query or "website")
    return str(Path(root_dir) / build_report_filename(slug=slug, report_kind="search", generated_at=result.generated_at, output_format=output_format))


def build_report_filename(*, slug: str, report_kind: str, generated_at: str, output_format: str) -> str:
    extension = "json" if output_format == "json" else "txt"
    return f"{slug}_{report_kind}_{report_date(generated_at)}.{extension}"


def report_date(generated_at: str) -> str:
    try:
        return datetime.fromisoformat(generated_at).strftime("%Y%m%d")
    except ValueError:
        return generated_at[:10].replace("-", "") or "unknown-date"


def derive_report_slug(source: str | None, fallback: str = "website") -> str:
    if not source:
        return sanitize_slug(fallback)
    parsed = urlparse(source)
    host = (parsed.netloc or "").lower().replace("www.", "")
    if host:
        parts = [part for part in host.split(".") if part]
        candidate = "-".join(parts[:-1] or parts)
        return sanitize_slug(candidate or fallback)
    path = parsed.path or source
    stem = Path(path).stem or fallback
    return sanitize_slug(stem)


def sanitize_slug(value: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return normalized or "website"



def render_text(result: AnalysisResult) -> str:
    lines: list[str] = []
    lines.append(f"SEO analysis for: {result.target_url}")
    lines.append(f"Generated at: {result.generated_at}")
    lines.append("")

    lines.append("Niche hypotheses:")
    for hypothesis in result.niche_hypotheses:
        evidence = ", ".join(hypothesis.evidence) if hypothesis.evidence else "n/a"
        lines.append(f"- {hypothesis.name} (confidence {hypothesis.confidence:.2f}) | evidence: {evidence}")
    if result.niche_summary:
        lines.append(f"- Summary: {result.niche_summary.summary}")
        lines.append(f"- Confidence band: {result.niche_summary.confidence_band}")
    lines.append("")

    lines.append("Target page signals:")
    lines.append(f"- Page type: {result.target.page_type}")
    lines.append(f"- Title: {result.target.title or '[missing]'}")
    lines.append(f"- Meta description: {result.target.meta_description or '[missing]'}")
    lines.append(f"- Headings found: {len(result.target.headings)}")
    lines.append(f"- Robots.txt found: {fmt_bool(result.target.robots_txt_found)}")
    lines.append(f"- Sitemap found: {fmt_bool(result.target.sitemap_found)}")
    lines.append("- Top keywords: " + format_keywords(result.target.top_keywords[:10]))
    lines.append("")

    lines.append("Insights:")
    for insight in result.insights or ["No critical issues detected by heuristic checks."]:
        lines.append(f"- {insight}")
    lines.append("")

    if result.query:
        lines.append(f"Query context: {result.query}")
        if result.search_result:
            context = result.search_result.context
            lines.append(
                f"- SERP provider={result.search_result.provider} | geo={context.geo or 'n/a'} | "
                f"language={context.language or 'n/a'} | device={context.device or 'n/a'} | "
                f"search_engine={context.search_engine or 'n/a'}"
            )
            lines.append(f"- Preserved SERP results: {len(result.search_result.results)} | primary shortlist: {len(result.search_result.primary_results)}")
        lines.append("")

    lines.append(f"Competitors analyzed: {len(result.competitors)}")
    for competitor in result.competitors:
        lines.append(f"- {competitor.page.resolved_url} [{competitor.page.page_type}]")
        if competitor.overlap_terms:
            lines.append(f"  overlap: {', '.join(competitor.overlap_terms)}")
        if competitor.gap_terms:
            lines.append(f"  gaps: {', '.join(competitor.gap_terms)}")
        for insight in competitor.insights:
            lines.append(f"  insight: {insight}")
    lines.append("")

    lines.append("SEO core recommendations:")
    for item in result.seo_core:
        support = ", ".join(item.supporting_terms) if item.supporting_terms else "-"
        score_suffix = ""
        matched_score = next((score for score in result.opportunity_scores if score.term == item.term), None)
        if matched_score:
            score_suffix = f" | llm_score={matched_score.score:.1f} ({matched_score.label})"
        lines.append(
            f"- {item.term} | cluster={item.cluster} | intent={item.intent} | priority={item.priority} | "
            f"source={item.source} | competitors={item.competitor_count} | support={support}{score_suffix}"
        )
    if not result.seo_core:
        lines.append("- No keyword opportunities were generated. Provide competitor inputs to surface more gaps.")

    if result.cluster_bundles:
        lines.append("")
        lines.append("Cluster bundles:")
        for bundle in result.cluster_bundles:
            page_types = ", ".join(bundle.page_types) if bundle.page_types else "n/a"
            lines.append(
                f"- cluster={bundle.cluster} | intent={bundle.primary_intent} | page_type={bundle.recommended_page_type} | "
                f"site_pages={bundle.page_count} | observed_types={page_types} | terms={', '.join(bundle.terms[:4])}"
            )
            if bundle.supporting_pages:
                lines.append(f"  supporting_pages: {', '.join(bundle.supporting_pages)}")

    if result.gap_explanations:
        lines.append("")
        lines.append("Content gap explanations:")
        for item in result.gap_explanations:
            lines.append(f"- {item.competitor_url} [{item.page_type}] -> {item.explanation}")

    if result.page_recommendations:
        lines.append("")
        lines.append("Page recommendations:")
        for item in result.page_recommendations:
            lines.append(
                f"- cluster={item.cluster} | page_type={item.recommended_page_type} | intent={item.primary_intent} | "
                f"terms={', '.join(item.target_terms[:4])}"
            )

    if result.content_brief:
        lines.append("")
        lines.append("Content brief draft:")
        lines.append(f"- Title: {result.content_brief.title}")
        lines.append(f"- Audience: {result.content_brief.audience}")
        lines.append(f"- Search intent: {result.content_brief.search_intent}")
        lines.append(f"- Primary keywords: {', '.join(result.content_brief.primary_keywords) or 'n/a'}")
        lines.append(f"- Supporting keywords: {', '.join(result.content_brief.supporting_keywords[:8]) or 'n/a'}")
        for section in result.content_brief.sections:
            lines.append(f"  section: {section}")
        for idea in result.content_brief.internal_link_ideas:
            lines.append(f"  internal_link: {idea}")
        if result.content_brief.call_to_action:
            lines.append(f"- CTA: {result.content_brief.call_to_action}")

    if result.crawled_pages:
        lines.append("")
        lines.append(f"Crawled target pages: {len(result.crawled_pages)}")
        for page in result.crawled_pages:
            lines.append(f"- {page.resolved_url} [{page.page_type}] | top keywords: {format_keywords(page.top_keywords[:6])}")

    if result.warnings:
        lines.append("")
        lines.append("Warnings:")
        for warning in result.warnings:
            lines.append(f"- {warning}")

    return "\n".join(lines)


def render_search_text(result: SearchResult) -> str:
    lines: list[str] = []
    lines.append(f"Search query: {result.query}")
    lines.append(f"Provider: {result.provider}")
    lines.append(f"Generated at: {result.generated_at}")
    lines.append(
        f"Context: geo={result.context.geo or 'n/a'} | language={result.context.language or 'n/a'} | "
        f"device={result.context.device or 'n/a'} | search_engine={result.context.search_engine or 'n/a'}"
    )
    lines.append("")
    lines.append(f"Results found: {len(result.results)}")
    lines.append(f"Primary shortlist: {len(result.primary_results)}")

    for entry in result.results:
        primary_marker = " *primary*" if any(primary.url == entry.url for primary in result.primary_results) else ""
        lines.append(f"{entry.position}. {entry.title}{primary_marker}")
        lines.append(f"   URL: {entry.url}")
        lines.append(f"   Page type: {entry.page_type}")
        if entry.snippet:
            lines.append(f"   Snippet: {entry.snippet}")

    if result.analyzed_pages:
        lines.append("")
        lines.append("Analyzed result pages:")
        for page in result.analyzed_pages:
            lines.append(f"- {page.resolved_url} [{page.page_type}]")
            lines.append(f"  Title: {page.title or '[missing]'}")
            lines.append(f"  Top keywords: {format_keywords(page.top_keywords[:8])}")

    if result.warnings:
        lines.append("")
        lines.append("Warnings:")
        for warning in result.warnings:
            lines.append(f"- {warning}")

    return "\n".join(lines)



def format_keywords(items: list[tuple[str, float]]) -> str:
    if not items:
        return "none"
    return ", ".join(f"{term} ({score:.1f})" for term, score in items)



def fmt_bool(value: bool | None) -> str:
    if value is None:
        return "n/a"
    return "yes" if value else "no"



def to_builtin(value: Any) -> Any:
    if is_dataclass(value):
        return {key: to_builtin(val) for key, val in asdict(value).items()}
    if isinstance(value, dict):
        return {key: to_builtin(val) for key, val in value.items()}
    if isinstance(value, list):
        return [to_builtin(item) for item in value]
    return value

