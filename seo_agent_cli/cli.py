from __future__ import annotations

import argparse
import sys

from .analyzer import SeoAnalysisService
from .crawler import FetchError
from .llm import LlmError
from .reporters import default_analysis_output_path, default_search_output_path, render_analysis, render_search_result, write_output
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
    analyze_parser.add_argument("--query", help="Keyword phrase used to auto-discover top competitors from SERP.")
    analyze_parser.add_argument(
        "--provider",
        default="duckduckgo",
        choices=("duckduckgo", "file"),
        help="SERP provider for query-driven competitor discovery.",
    )
    analyze_parser.add_argument("--serp-source", help="Fixture HTML path for the file-based SERP provider.")
    analyze_parser.add_argument("--geo", help="Optional GEO market hint, for example: ua, pl, us.")
    analyze_parser.add_argument("--language", help="Optional language hint, for example: uk, ru, en.")
    analyze_parser.add_argument("--device", choices=("desktop", "mobile"), help="Optional device hint for SERP context.")
    analyze_parser.add_argument("--search-engine", help="Optional search engine hint, e.g. google, duckduckgo.")
    analyze_parser.add_argument("--crawl-site", action="store_true", help="Analyze a bounded sample of internal links from the target page and enrich site-wide cluster coverage.")
    analyze_parser.add_argument("--page-limit", type=int, default=1, help="Maximum number of target pages to inspect including the seed page.")
    analyze_parser.add_argument(
        "--llm-provider",
        default="local",
        choices=("local", "none", "ollama"),
        help="Phase 3 enrichment provider. 'local' is deterministic and offline-friendly; 'ollama' supports Ollama-compatible local or cloud inference.",
    )
    analyze_parser.add_argument("--llm-model", help="Model name for external LLM providers such as Ollama. Defaults to deepseek-v3.2:cloud.")
    analyze_parser.add_argument("--llm-host", help="Base URL for an Ollama-compatible endpoint, e.g. http://127.0.0.1:11434.")
    analyze_parser.add_argument("--llm-timeout", type=int, help="Optional timeout in seconds for external LLM calls. Defaults to 250s for Ollama.")
    analyze_parser.add_argument("--brief-audience", default="marketing team", help="Audience description for the generated content brief.")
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
    search_parser.add_argument("--geo", help="Optional GEO market hint, for example: ua, pl, us.")
    search_parser.add_argument("--language", help="Optional language hint, for example: uk, ru, en.")
    search_parser.add_argument("--device", choices=("desktop", "mobile"), help="Optional device hint for SERP context.")
    search_parser.add_argument("--search-engine", help="Optional search engine hint, e.g. google, duckduckgo.")
    search_parser.add_argument(
        "--analyze-pages",
        action="store_true",
        help="Fetch and analyze the returned SERP landing pages for top keywords.",
    )
    search_parser.add_argument("--timeout", type=int, default=10, help="HTTP timeout in seconds for remote sources.")
    search_parser.add_argument("--format", choices=("text", "json"), default="text", help="Output format.")
    search_parser.add_argument("--output", help="Optional file path to write the report to.")

    serve_parser = subparsers.add_parser(
        "serve",
        help="Run the Phase 4 FastAPI backend with async jobs and artifact exports.",
    )
    serve_parser.add_argument("--host", default="127.0.0.1", help="Host interface to bind the API server to.")
    serve_parser.add_argument("--port", type=int, default=8000, help="Port for the API server.")
    serve_parser.add_argument("--artifacts-dir", default="data", help="Directory for job metadata and exported artifacts.")

    return parser



def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "analyze":
        if args.max_competitors < 1 or args.max_competitors > 10:
            parser.error("--max-competitors must be between 1 and 10")
        if args.max_core < 1 or args.max_core > 100:
            parser.error("--max-core must be between 1 and 100")
        if args.page_limit < 1 or args.page_limit > 20:
            parser.error("--page-limit must be between 1 and 20")
        return run_analyze(args)

    if args.command == "search":
        if args.top < 1 or args.top > 10:
            parser.error("--top must be between 1 and 10")
        return run_search(args)

    if args.command == "serve":
        if args.port < 1 or args.port > 65535:
            parser.error("--port must be between 1 and 65535")
        return run_server(args)

    parser.error(f"Unknown command: {args.command}")



def run_analyze(args: argparse.Namespace) -> int:
    service = SeoAnalysisService()
    try:
        result = service.analyze(
            target_source=args.site,
            competitor_sources=args.competitor,
            serp_file=args.serp_file,
            query=args.query,
            serp_provider_name=args.provider,
            serp_source=args.serp_source,
            geo=args.geo,
            language=args.language,
            device=args.device,
            search_engine=args.search_engine,
            crawl_site=args.crawl_site,
            page_limit=args.page_limit,
            llm_provider_name=args.llm_provider,
            llm_model=args.llm_model,
            llm_host=args.llm_host,
            llm_timeout=args.llm_timeout,
            brief_audience=args.brief_audience,
            max_competitors=args.max_competitors,
            max_core_terms=args.max_core,
            timeout=args.timeout,
        )
    except (FetchError, OSError, ValueError, LlmError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    rendered = render_analysis(result, output_format=args.format)
    output_path = args.output or default_analysis_output_path(result, output_format=args.format)
    emit_output(rendered)
    write_output(rendered, output_path)
    return 0


def run_search(args: argparse.Namespace) -> int:
    try:
        provider = create_serp_provider(args.provider, source=args.serp_source)
        service = SearchService(provider=provider)
        result = service.search(
            query=args.query,
            limit=args.top,
            preserve_limit=10,
            analyze_pages=args.analyze_pages,
            timeout=args.timeout,
            geo=args.geo,
            language=args.language,
            device=args.device,
            search_engine=args.search_engine,
        )
    except (SerpError, FetchError, OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    rendered = render_search_result(result, output_format=args.format)
    output_path = args.output or default_search_output_path(result, output_format=args.format)
    emit_output(rendered)
    write_output(rendered, output_path)
    return 0


def run_server(args: argparse.Namespace) -> int:
    try:
        import uvicorn
    except ImportError:
        print("Error: FastAPI server dependencies are not installed. Install project dependencies first.", file=sys.stderr)
        return 1

    from .jobs import JobManager
    from .server import create_app

    app = create_app(JobManager.default(args.artifacts_dir))
    uvicorn.run(app, host=args.host, port=args.port)
    return 0


def emit_output(content: str) -> None:
    try:
        print(content)
    except UnicodeEncodeError:
        sys.stdout.buffer.write(content.encode("utf-8", errors="replace") + b"\n")


