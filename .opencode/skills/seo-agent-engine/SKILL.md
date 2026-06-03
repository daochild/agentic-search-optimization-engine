---
name: seo-agent-engine
description: Guides how to use the agentic SEO analysis engine for competitor comparison, keyword discovery, and SERP analysis. Use when users ask about SEO analysis, keyword research, competitor analysis, or how to run the engine commands.
---

# SEO Agent Engine Guide

This engine provides automated SEO analysis, competitor comparison, and keyword opportunity discovery.

## Quick Start

### Basic Page Analysis
Analyze a single page with competitor context:
```bash
python3 main.py analyze --site example.com --competitor competitor.com --llm-provider none --format json
```

### Search-Driven Discovery
Discover competitors and opportunities via SERP query:
```bash
python3 main.py search --query "seo tools for marketing" --provider file --serp-source results.html --format text
```

### Run the API Server
Start the FastAPI server for job-based analysis:
```bash
python3 main.py serve --host 127.0.0.1 --port 8000 --artifacts-dir data
```

## CLI Commands

### `analyze` - Page Analysis
```bash
python3 main.py analyze --site <url|path> [options]
```

**Required:**
- `--site`: Target URL or local HTML file path

**Optional:**
- `--competitor`: Competitor URL/path (repeatable)
- `--query`: Search query for SERP-driven competitor discovery
- `--serp-source`: Local SERP results file (for offline mode)
- `--llm-provider`: `none`, `local`, or `ollama`
- `--format`: Output format (`text` or `json`)

**Examples:**
```bash
python3 main.py analyze --site tests/fixtures/target_site.html --competitor tests/fixtures/competitor_agency.html --llm-provider none --format json
python3 main.py analyze --site example.com --query "buy coffee machine" --llm-provider ollama --format text
```

### `search` - SERP Analysis
```bash
python3 main.py search --query <query> --provider <provider> [options]
```

**Required:**
- `--query`: Search query
- `--provider`: SERP provider (`file` for local, `duckduckgo`, or `none`)

**Optional:**
- `--serp-source`: Local SERP HTML file (for file provider)
- `--geo`: Geographic targeting
- `--language`: Language targeting
- `--format`: Output format

**Examples:**
```bash
python3 main.py search --query "купить машину украина" --provider file --serp-source tests/fixtures/duckduckgo_search_results.html --format text
python3 main.py search --query "seo services usa" --provider duckduckgo --format json
```

### `serve` - API Server
```bash
python3 main.py serve [options]
```

**Optional:**
- `--host`: Server host (default: `127.0.0.1`)
- `--port`: Server port (default: `8000`)
- `--artifacts-dir`: Output directory (default: `data`)

**Examples:**
```bash
python3 main.py serve --host 127.0.0.1 --port 8000 --artifacts-dir data
```

After starting the server, submit jobs via:
```bash
curl -X POST http://127.0.0.1:8000/api/analyze -H "Content-Type: application/json" -d '{"site": "example.com"}'
```

## Output Format

### Text Output
Human-readable summary with:
- Niche hypotheses and confidence scores
- Keyword opportunities with priority labels
- Competitor gap analysis
- AI compliance recommendations (if detected)
- Technical SEO insights

### JSON Output
Structured data including:
- Full `AnalysisResult` with all fields
- `target`, `competitors`, `seo_core`, `insights`
- `search_result` (if query-driven)
- `content_brief` with AI disclosure guidance
- Warnings and AI detection signals

## AI Content Compliance

The engine now includes Google Search's AI content detection:
- Detects AI-generated images and text via HTML analysis
- Reports IPTC DigitalSourceType metadata recommendations
- Adds content creation disclosure guidance
- AI-specific fields in `PageSeoData`, `CompetitorAnalysis`, and `ContentBriefDraft`

See `AI_COMPLIANCE.md` for complete implementation details.

## Architecture

**Runtime path:**
```
CLI/API input -> seo_agent_cli/cli.py OR server.py -> jobs.py (API) -> analyzer.py OR search.py -> crawler.py OR serp.py -> extractors.py -> heuristics.py -> llm.py (optional) -> reporters.py
```

**Core modules:**
- `seo_agent_cli/cli.py`: Command-line argument parsing
- `seo_agent_cli/server.py`: FastAPI job-based API
- `seo_agent_cli/jobs.py`: In-process job queue with file persistence
- `seo_agent_cli/analyzer.py`: Page analysis, competitor merging, LLM enrichment
- `seo_agent_cli/search.py`: SERP workflow and query-driven discovery
- `seo_agent_cli/extractors.py`: HTML parsing and SEO signal extraction
- `seo_agent_cli/heuristics.py`: Keyword scoring, intent classification, niche inference
- `seo_agent_cli/llm.py`: Ollama enrichment with fallback to local heuristics
- `seo_agent_cli/reporters.py`: Text/JSON report generation

## Domain Models

All models are `@dataclass(slots=True)` in `seo_agent_cli/models.py`:

- `PageSeoData`: Page title, meta description, headings, keywords, AI signals
- `CompetitorAnalysis`: Overlap/gap terms, insights, AI compliance
- `KeywordOpportunity`: Priority labels, intent, competitor coverage
- `ContentBriefDraft`: Title, sections, internal links, AI disclosure recommendations
- `AnalysisResult`: Complete analysis with target, competitors, SEO core, recommendations

## Testing

Run the built-in test suite:
```bash
python3 -m unittest discover -s tests -v
```

All tests use `unittest` with HTML/JSON fixtures under `tests/fixtures/`.

## Notes

- **Offline mode**: Use `--provider file` and local fixtures for deterministic testing
- **LLM fallback**: Ollama failures automatically fall back to local heuristic enrichment
- **Content warnings**: Missing title/headings generate warnings, not failures
- **Domain promotion**: Bare domains are automatically promoted to `https://domain.com`

## References

- `README.md`: Project overview and setup
- `ARCHITECTURE.md`: System design and module boundaries
- `AI_COMPLIANCE.md`: Google Search AI content guidelines adherence
- `AGENTS.md`: Agent workflows and entry points
