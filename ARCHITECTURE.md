# ARCHITECTURE — Agentic Search Optimization Engine

## 1. Overview

Текущий проект реализован как Python Phase 4 backend MVP с CLI, FastAPI server mode, file-backed job queue и офлайн-дружественным пайплайном. Архитектура построена так, чтобы дальше перейти к PostgreSQL/Redis worker model.

## 2. Current architecture layers

### 2.1 CLI layer

Файл: [`seo_agent_cli/cli.py`](seo_agent_cli/cli.py)

Ответственность:

- parsing CLI arguments;
- запуск команды `analyze`;
- валидация лимитов;
- вывод результата в `text` или `json`.

### 2.2 Orchestration layer

Файл: [`seo_agent_cli/analyzer.py`](seo_agent_cli/analyzer.py)

Ответственность:

- orchestration end-to-end анализа;
- загрузка target page;
- объединение competitor inputs;
- gap / overlap analysis;
- сбор итогового `AnalysisResult`.

### 2.3 Data acquisition layer

Файл: [`seo_agent_cli/crawler.py`](seo_agent_cli/crawler.py)

Ответственность:

- нормализация source input;
- поддержка `file://`, Windows paths, URLs, domains;
- загрузка HTML;
- optional probing `robots.txt` и `sitemap.xml` для remote HTTP sources.

### 2.3.1 SERP acquisition layer

Файлы: [`seo_agent_cli/serp.py`](seo_agent_cli/serp.py), [`seo_agent_cli/search.py`](seo_agent_cli/search.py)

Ответственность:

- direct query search by keyword phrase;
- support for `geo`, `language`, `device`, `search_engine` metadata;
- preserve up to 10 SERP results;
- select primary top-5 shortlist;
- page type classification for SERP entries.

### 2.4 Extraction layer

Файл: [`seo_agent_cli/extractors.py`](seo_agent_cli/extractors.py)

Ответственность:

- parsing HTML;
- извлечение title, meta, headings, links;
- tokenization;
- heuristic keyword weighting;
- построение phrase-level keyword scores.

### 2.5 Heuristic intelligence layer

Файл: [`seo_agent_cli/heuristics.py`](seo_agent_cli/heuristics.py)

Ответственность:

- niche inference;
- page insights;
- competitor insights;
- keyword opportunity ranking;
- intent and cluster inference;
- page type classification;
- crawl summary insights.

### 2.5.1 LLM enrichment layer

Файл: [`seo_agent_cli/llm.py`](seo_agent_cli/llm.py)

Ответственность:

- provider abstraction for enrichment;
- deterministic local heuristic provider by default;
- optional Ollama-backed external local provider;
- task-aware prompt registry and prompt versioning for each enrichment task;
- invalid/truncated JSON retry with stricter repair instructions;
- dedicated LLM timeout override for slower cloud-backed Ollama models;
- niche evidence summarization;
- opportunity scoring;
- content-gap explanations;
- page recommendations;
- content brief drafting.

### 2.6 Presentation layer

Файл: [`seo_agent_cli/reporters.py`](seo_agent_cli/reporters.py)

Ответственность:

- text rendering;
- JSON rendering;
- Markdown / CSV artifact rendering;
- file output.

### 2.6.1 Job orchestration layer

Файл: [`seo_agent_cli/jobs.py`](seo_agent_cli/jobs.py)

Ответственность:

- file-backed persistence for job metadata;
- background worker thread and queue;
- async execution for `analyze` / `search` jobs;
- artifact generation in `json`, `text`, `markdown`, `csv`;
- preview/status contract for API clients.

### 2.6.2 API layer

Файл: [`seo_agent_cli/server.py`](seo_agent_cli/server.py)

Ответственность:

- FastAPI app factory;
- HTTP endpoints for job creation and polling;
- artifact listing and download;
- lifecycle integration with `JobManager`.

### 2.7 Domain model layer

Файл: [`seo_agent_cli/models.py`](seo_agent_cli/models.py)

Ответственность:

- typed data contracts;
- unified result shape;
- transfer object definitions.

## 3. Current command flow

```text
CLI input
  -> cli.py
  -> server.py (optional API mode)
  -> jobs.py (optional async job mode)
  -> search.py / serp.py (optional query mode)
  -> analyzer.py
  -> llm.py (optional/local enrichment)
  -> crawler.py
  -> extractors.py
  -> heuristics.py
  -> reporters.py
  -> stdout / file
```

## 4. Data contracts

### 4.1 Input contract

Minimal input:

- `site`

Optional input:

- `competitor[]`
- `serp_file`
- `query`
- `provider`
- `serp_source`
- `geo`
- `language`
- `device`
- `search_engine`
- `crawl_site`
- `page_limit`
- `max_competitors`
- `max_core`
- `timeout`
- `llm_timeout`
- `format`
- `output`

API/job-specific input:

- `host`
- `port`
- `artifacts_dir`

### 4.2 Output contract

Root object:

- `target_url`
- `generated_at`
- `niche_hypotheses[]`
- `target`
- `query`
- `search_result`
- `competitors[]`
- `crawled_pages[]`
- `niche_summary`
- `opportunity_scores[]`
- `gap_explanations[]`
- `page_recommendations[]`
- `cluster_bundles[]`
- `content_brief`
- `seo_core[]`
- `insights[]`
- `warnings[]`

Job object:

- `job_id`
- `kind`
- `status`
- `created_at`
- `started_at`
- `finished_at`
- `params`
- `error`
- `artifacts`
- `result_preview`

## 5. Current Phase 3 behavior

- `search` mode can work directly from a keyword phrase like `купить машину украина`;
- `analyze` mode can use `--query` to auto-discover competitors from SERP;
- SERP keeps up to 10 raw results and derives a primary shortlist of up to 5;
- target analysis can optionally crawl a bounded set of internal links;
- reports expose page types for target, SERP entries, and competitors.
- local LLM-style enrichment adds scoring, summaries, recommendations, and draft briefs.
- Ollama can be used as an external local model endpoint with fallback to `local` enrichment.
- DeepSeek via Ollama is currently exercised with `think=false`, structured JSON contracts, and one automatic repair retry.
- FastAPI server mode exposes async `analyze` and `search` jobs.
- completed jobs persist metadata and artifacts in a file-backed store.
- each finished job exports `json`, `text`, `markdown`, and `csv` artifacts.

## 6. Planned target architecture

## 6.1 Future modules

### `NicheProfiler`

- aggregates target site signals;
- proposes niche hypotheses;
- later enriched by LLM.

### `TargetSiteAnalyzer`

- crawls multiple pages;
- computes site-wide keyword coverage;
- groups pages by intent / template.

### `SerpCollector`

- uses Perplexity, Google APIs, or SERP providers;
- stores up to 10 results per query-set;
- selects top 5 when results are homogeneous.

### `CompetitorAnalyzer`

- fetches top competitor pages;
- classifies templates;
- compares topical and keyword coverage.

### `LlmEvaluator`

- summarizes evidence;
- scores content gaps;
- refines intent and priority;
- generates actionable recommendations.

Статус: **Phase 4 backend MVP partially implemented through `server.py` + `jobs.py` with file-backed persistence**.

### `KeywordCoreBuilder`

- merges target + SERP + competitor + LLM signals;
- deduplicates terms;
- groups into clusters;
- produces final SEO core.

## 6.2 Future runtime topology

```text
CLI / REST API
   -> App service
   -> Job queue
   -> Workers
      -> Fetcher
      -> SERP collector
      -> Competitor analyzer
      -> LLM evaluator
   -> PostgreSQL / Redis / object storage
   -> Report exporter
```

## 7. Design decisions

### Decision 1: Python-first

Причина:

- лучшая скорость разработки для SEO + LLM + parsing задач;
- простой local MVP;
- хорошая эволюция в API / workers.

### Decision 2: stdlib-first MVP

Причина:

- stdlib-first core analysis logic;
- минимальный backend stack for API mode;
- легкий запуск на Windows.

### Decision 4: file-backed Phase 4 persistence first

Причина:

- быстрее перейти от CLI к usable backend;
- не блокировать Phase 4 на PostgreSQL/Redis инфраструктуре;
- сохранить детерминированные integration tests для jobs API.

### Decision 3: offline fixtures for tests

Причина:

- детерминированность;
- отсутствие flaky network tests;
- удобство локальной разработки.

## 8. Known limitations of current architecture

- crawl mode ограничен небольшим bounded sample, а не полным сайтом;
- нет real-time search volume;
- external provider support currently includes Ollama; other hosted LLM providers are not connected yet;
- current Phase 4 persistence is file-backed, not PostgreSQL-backed;
- current worker model is in-process thread queue, not distributed workers;
- нет distributed crawling;
- SERP provider сейчас ограничен DuckDuckGo HTML / file fixtures, без production-grade API.

## 9. Extension path

1. заменить file-backed persistence на PostgreSQL/Redis;
2. добавить richer SERP provider/API;
3. вынести worker queue в отдельный process/runtime;
4. добавить dashboard и scheduled re-runs;
5. добавить внешние integrations/export sinks.

