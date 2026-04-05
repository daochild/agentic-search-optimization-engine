from __future__ import annotations

import argparse
import sys

from .analyzer import SeoAnalysisService
from .crawler import FetchError
from .reporters import render_analysis, render_search_result, write_output
from .search import SearchService
from .serp import SerpError, create_serp_provider



def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="seo-agent",
        description="Command-line SEO analysis agent for target sites and competitors.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze_parser = subparsers.add_parser(
        "analyze",
        help="Analyze a target site or local HTML file and build an SEO core.",
    )
    analyze_parser.add_argument("--site", required=True, help="Target domain, URL, local file path, or file:// URI.")
    analyze_parser.add_argument(
        "--competitor",
        action="append",
        default=[],
        help="Competitor domain, URL, local file path, or file:// URI. Repeat the flag to add more competitors.",
    )
    analyze_parser.add_argument(
        "--serp-file",
        help="Path to a JSON array of competitor URLs or objects with 'url'/'domain' fields.",
    )
    analyze_parser.add_argument("--max-competitors", type=int, default=5, help="Maximum number of competitors to analyze (1-10).")
    analyze_parser.add_argument("--max-core", type=int, default=20, help="Maximum number of SEO-core opportunities to return.")
    analyze_parser.add_argument("--timeout", type=int, default=10, help="HTTP timeout in seconds for remote sources.")
    analyze_parser.add_argument("--format", choices=("text", "json"), default="text", help="Output format.")
    analyze_parser.add_argument("--output", help="Optional file path to write the report to.")

    search_parser = subparsers.add_parser(
        "search",
        help="Search directly by keyword phrase, for example: 'купить машину украина'.",
    )
    search_parser.add_argument("--query", required=True, help="Keyword phrase to search for.")
    search_parser.add_argument("--top", type=int, default=5, help="Maximum number of SERP results to return (1-10).")
    search_parser.add_argument(
        "--provider",
        default="duckduckgo",
        choices=("duckduckgo", "file"),
        help="SERP provider to use. 'file' is useful for offline tests.",
    )
    search_parser.add_argument("--serp-source", help="Fixture HTML path for the file-based SERP provider.")
    search_parser.add_argument(
        "--analyze-pages",
        action="store_true",
        help="Fetch and analyze the returned SERP landing pages for top keywords.",
    )
    search_parser.add_argument("--timeout", type=int, default=10, help="HTTP timeout in seconds for remote sources.")
    search_parser.add_argument("--format", choices=("text", "json"), default="text", help="Output format.")
    search_parser.add_argument("--output", help="Optional file path to write the report to.")

    return parser



def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "analyze":
        if args.max_competitors < 1 or args.max_competitors > 10:
            parser.error("--max-competitors must be between 1 and 10")
        if args.max_core < 1 or args.max_core > 100:
            parser.error("--max-core must be between 1 and 100")
        return run_analyze(args)

    if args.command == "search":
        if args.top < 1 or args.top > 10:
            parser.error("--top must be between 1 and 10")
        return run_search(args)

    parser.error(f"Unknown command: {args.command}")



def run_analyze(args: argparse.Namespace) -> int:
    service = SeoAnalysisService()
    try:
        result = service.analyze(
            target_source=args.site,
            competitor_sources=args.competitor,
            serp_file=args.serp_file,
            max_competitors=args.max_competitors,
            max_core_terms=args.max_core,
            timeout=args.timeout,
        )
    except (FetchError, OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    rendered = render_analysis(result, output_format=args.format)
    emit_output(rendered)
    write_output(rendered, args.output)
    return 0


def run_search(args: argparse.Namespace) -> int:
    try:
        provider = create_serp_provider(args.provider, source=args.serp_source)
        service = SearchService(provider=provider)
        result = service.search(
            query=args.query,
            limit=args.top,
            analyze_pages=args.analyze_pages,
            timeout=args.timeout,
        )
    except (SerpError, FetchError, OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    rendered = render_search_result(result, output_format=args.format)
    emit_output(rendered)
    write_output(rendered, args.output)
    return 0


def emit_output(content: str) -> None:
    try:
        print(content)
    except UnicodeEncodeError:
        sys.stdout.buffer.write(content.encode("utf-8", errors="replace") + b"\n")


