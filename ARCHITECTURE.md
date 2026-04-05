# ARCHITECTURE — Agentic Search Optimization Engine

## 1. Overview

Текущий проект реализован как Python CLI MVP с офлайн-дружественным пайплайном. Архитектура построена так, чтобы легко эволюционировать в API + worker model.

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
- intent and cluster inference.

### 2.6 Presentation layer

Файл: [`seo_agent_cli/reporters.py`](seo_agent_cli/reporters.py)

Ответственность:

- text rendering;
- JSON rendering;
- file output.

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
  -> analyzer.py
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
- `max_competitors`
- `max_core`
- `timeout`
- `format`
- `output`

### 4.2 Output contract

Root object:

- `target_url`
- `generated_at`
- `niche_hypotheses[]`
- `target`
- `competitors[]`
- `seo_core[]`
- `insights[]`
- `warnings[]`

## 5. Planned target architecture

## 5.1 Future modules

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

### `KeywordCoreBuilder`

- merges target + SERP + competitor + LLM signals;
- deduplicates terms;
- groups into clusters;
- produces final SEO core.

## 5.2 Future runtime topology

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

## 6. Design decisions

### Decision 1: Python-first

Причина:

- лучшая скорость разработки для SEO + LLM + parsing задач;
- простой local MVP;
- хорошая эволюция в API / workers.

### Decision 2: stdlib-first MVP

Причина:

- минимум зависимостей;
- простой bootstrap;
- легкий запуск на Windows.

### Decision 3: offline fixtures for tests

Причина:

- детерминированность;
- отсутствие flaky network tests;
- удобство локальной разработки.

## 7. Known limitations of current architecture

- анализируется одна страница, а не весь сайт;
- нет real-time search volume;
- нет LLM scoring;
- нет distributed crawling;
- SERP пока приходит извне, а не собирается автоматически.

## 8. Extension path

1. добавить `serp.py` с адаптером к SERP provider;
2. добавить `llm.py` и структурированный scoring;
3. перейти на `FastAPI` для server mode;
4. добавить persistence layer;
5. добавить scheduled jobs and exports.

