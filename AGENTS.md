# AGENTS.md

## Snapshot
- This repo is a **Phase 4 backend MVP**: a Python CLI plus FastAPI backend for SEO analysis, competitor comparison, SERP-driven discovery, and report export. See `README.md` and `ARCHITECTURE.md`.
- Core runtime path: CLI/API input -> `seo_agent_cli/cli.py` or `seo_agent_cli/server.py` -> `seo_agent_cli/jobs.py` (API only) -> `seo_agent_cli/analyzer.py` / `seo_agent_cli/search.py` -> `crawler.py` / `serp.py` -> `extractors.py` -> `heuristics.py` -> optional `llm.py` enrichment -> `reporters.py`.
- Domain contracts live in `seo_agent_cli/models.py` as `@dataclass(slots=True)` types; preserve those shapes because renderers and API responses rely on them.

## AI Content Compliance
The engine now includes Google Search's generative AI content compliance features:
- AI image detection via HTML content analysis (`extractors.py:84-99`)
- AI text generation detection (`extractors.py:101-112`)
- AI content disclosure tracking (`extractors.py:101-112`)
- Automated recommendations for IPTC DigitalSourceType metadata and content creation disclosures
- AI-specific fields in `PageSeoData`, `CompetitorAnalysis`, and `ContentBriefDraft` models
- See `AI_COMPLIANCE.md` for complete implementation details and Google Search requirements.

## Entry points and component boundaries
- `main.py` and `seo_agent_cli/__main__.py` are thin wrappers around `seo_agent_cli.cli:main`, and `cli.py` owns argument parsing plus range validation for `analyze`, `search`, and `serve`.
- `seo_agent_cli/analyzer.py` is the main orchestration layer for page analysis, competitor merging, query-driven discovery, bounded crawl, and LLM enrichment.
- `seo_agent_cli/search.py` is a separate SERP workflow; it can optionally analyze landing pages with `SeoAnalysisService.analyze_page()`.
- `seo_agent_cli/jobs.py` is an in-process thread queue with file-backed persistence; API mode is not backed by Redis/Postgres yet.

## Project-specific behavior to preserve
- Offline determinism is intentional. Tests use `unittest` plus HTML/JSON fixtures under `tests/fixtures/`; prefer `provider="file"` and fixture-driven coverage over live network tests.
- `crawler.normalize_source()` accepts local paths, `file://`, bare domains, and URLs; bare domains are promoted to `https://example.com`.
- Content issues usually become **warnings**, not failures. Example: missing title/headings in `SeoAnalysisService.analyze_page()` appends warning strings instead of aborting.
- Query-driven analysis merges explicit competitors, `--serp-file`, and SERP shortlist results, then dedupes and caps inputs. `search.py` preserves up to 10 results; `serp.select_primary_results()` picks a top shortlist with page-type diversity.
- `cluster_bundles` are site-aware: `analyzer.py` now builds them from the target page plus any bounded crawl sample, so fields like `page_count`, `page_types`, and `supporting_pages` should stay backward-compatible.
- Keyword opportunities are heuristic and label-driven. In `heuristics.py`, preserve existing labels such as `high|medium|maintain|low`, sources like `competitor_gap`, and page types like `listing`, `service`, `guide`, `landing`.
- LLM behavior is deliberately structured: `llm.py` uses prompt versioning (`phase3-v3/*`), JSON-only contracts, Ollama retries for malformed/truncated JSON, and fallback to local enrichment when Ollama fails.
- Report filenames and job artifacts are part of the public workflow. Keep slug/date naming compatible with `reporters.py` and `jobs.py` (for example `target-site_analysis_YYYYMMDD.json`).

## Developer workflows
- Install in editable mode from repo root:
  ```bash
  python3 -m pip install -e .
  ```
- Run the CLI entrypoint during development:
  ```bash
  python3 main.py analyze --site tests/fixtures/target_site.html --competitor tests/fixtures/competitor_agency.html --llm-provider none --format json
  python3 main.py search --query "купить машину украина" --provider file --serp-source tests/fixtures/duckduckgo_search_results.html --format text
  python3 main.py serve --host 127.0.0.1 --port 8000 --artifacts-dir data
  ```
- Run tests with the built-in suite, not pytest:
  ```bash
  python3 -m unittest discover -s tests -v
  ```
- In this Linux checkout, `python` was not available; use `python3` unless you have a local shim.
- `tests/test_server.py` needs FastAPI installed. If the suite fails on `ModuleNotFoundError: fastapi`, install project dependencies first.

## Files worth reading before edits
- `seo_agent_cli/analyzer.py`, `seo_agent_cli/heuristics.py`, and `seo_agent_cli/llm.py`: orchestration, ranking labels, and enrichment/fallback behavior.
- `seo_agent_cli/extractors.py`: AI content detection (image, text, disclosure signals).
- `seo_agent_cli/models.py`: dataclass definitions with AI-specific fields (`has_ai_images`, `has_ai_generated_text`, `ai_content_disclosure`, `ai_compliance`, `ai_disclosure_recommendation`).
- `seo_agent_cli/jobs.py` + `seo_agent_cli/server.py`: async job lifecycle, artifact export, and API envelope.
- `tests/test_cli.py`, `tests/test_search.py`, `tests/test_llm.py`, `tests/test_server.py`: the clearest executable spec for expected behavior.
- `AI_COMPLIANCE.md`: complete guide to AI content detection and Google Search compliance.

## When making changes
- Prefer small stdlib-first changes; the project intentionally keeps core analysis logic lightweight.
- Maintain backward-compatible output keys (`seo_core`, `search_result`, `warnings`, artifact names) because CLI text/JSON and API job polling all depend on them.
- Add or update fixture-based `unittest` coverage alongside behavior changes, especially for parser behavior, output contracts, and fallback paths.
- Do not reveal personal nicknames, usernames, or absolute local filesystem paths in docs, examples, logs, or generated guidance; use placeholders like `<project-root>`, `<artifacts-dir>`, or `tests/fixtures/...` instead.
