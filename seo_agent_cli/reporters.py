from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from .models import AnalysisResult, SearchResult



def render_analysis(result: AnalysisResult, output_format: str = "text") -> str:
    if output_format == "json":
        return json.dumps(to_builtin(result), ensure_ascii=False, indent=2)
    return render_text(result)


def render_search_result(result: SearchResult, output_format: str = "text") -> str:
    if output_format == "json":
        return json.dumps(to_builtin(result), ensure_ascii=False, indent=2)
    return render_search_text(result)



def write_output(content: str, output_path: str | None) -> None:
    if not output_path:
        return
    path = Path(output_path)
    path.write_text(content + ("\n" if not content.endswith("\n") else ""), encoding="utf-8")



def render_text(result: AnalysisResult) -> str:
    lines: list[str] = []
    lines.append(f"SEO analysis for: {result.target_url}")
    lines.append(f"Generated at: {result.generated_at}")
    lines.append("")

    lines.append("Niche hypotheses:")
    for hypothesis in result.niche_hypotheses:
        evidence = ", ".join(hypothesis.evidence) if hypothesis.evidence else "n/a"
        lines.append(f"- {hypothesis.name} (confidence {hypothesis.confidence:.2f}) | evidence: {evidence}")
    lines.append("")

    lines.append("Target page signals:")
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

    lines.append(f"Competitors analyzed: {len(result.competitors)}")
    for competitor in result.competitors:
        lines.append(f"- {competitor.page.resolved_url}")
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
        lines.append(
            f"- {item.term} | cluster={item.cluster} | intent={item.intent} | priority={item.priority} | "
            f"source={item.source} | competitors={item.competitor_count} | support={support}"
        )
    if not result.seo_core:
        lines.append("- No keyword opportunities were generated. Provide competitor inputs to surface more gaps.")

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
    lines.append("")
    lines.append(f"Results found: {len(result.results)}")

    for entry in result.results:
        lines.append(f"{entry.position}. {entry.title}")
        lines.append(f"   URL: {entry.url}")
        if entry.snippet:
            lines.append(f"   Snippet: {entry.snippet}")

    if result.analyzed_pages:
        lines.append("")
        lines.append("Analyzed result pages:")
        for page in result.analyzed_pages:
            lines.append(f"- {page.resolved_url}")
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

