# TODO — Agentic Search Optimization Engine

## MVP completed

- [x] Create Python CLI package
- [x] Add `analyze` command
- [x] Support local HTML / URL / domain input
- [x] Extract on-page SEO signals
- [x] Infer niche hypotheses heuristically
- [x] Compare target page against competitor pages
- [x] Generate SEO-core opportunities
- [x] Add JSON and text output
- [x] Add fixture-based unit tests
- [x] Add project documentation
- [x] Add direct keyword phrase search mode

## Next: Phase 2 — smarter acquisition

- [x] Add `serp.py` adapter interface
- [x] Integrate one SERP provider
- [x] Support `geo`, `language`, `device`, `search_engine`
- [x] Collect top 5 primary competitors
- [x] Preserve up to 10 diverse SERP results when intent differs
- [x] Add page type classification for competitor URLs
- [x] Add site-wide crawl mode with page limit

## Next: Phase 3 — LLM layer

- [x] Add provider abstraction for LLM calls
- [x] Summarize niche hypotheses using evidence blocks
- [x] Score keyword opportunities using structured prompts
- [x] Add content-gap explanations
- [x] Generate page recommendations per keyword cluster
- [x] Produce content brief draft from cluster bundle
- [x] Add external LLM provider integration
- [x] Add prompt/version management for enrichment logic

## Next: Phase 4 — production backend

- [ ] Add `FastAPI` server mode
- [ ] Add async jobs / workers
- [ ] Add PostgreSQL storage for runs and outputs
- [ ] Add Redis for queue / caching
- [ ] Add export to CSV / Markdown / JSON artifact folder
- [ ] Add auth / multi-tenant separation if productized

## Quality / engineering

- [x] Add more parser edge-case tests
- [ ] Add tests for malformed HTML
- [ ] Add tests for empty title / description cases
- [x] Add tests for `--serp-file`
- [x] Add tests for direct keyword search mode
- [ ] Add tests for remote HTTP source handling
- [ ] Add lint / format configuration
- [ ] Add CI workflow

## Product decisions to validate

- [ ] Which SERP provider to use first
- [ ] Whether LLM should be optional or required
- [ ] Whether SEO core should include volume / difficulty from third-party APIs
- [ ] Whether output should be page-level or site-level by default
- [ ] How to rank top 5 vs top 10 diverse competitors in reports

