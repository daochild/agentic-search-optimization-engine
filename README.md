# agentic-search-optimization-engine

Python CLI-приложение для базового SEO-анализа целевого сайта, сравнения с конкурентами и генерации SEO-ядра.

Текущий статус: **Phase 2 CLI MVP, runnable, offline-friendly**.

## Что уже реализовано

- CLI-команда `analyze`
- CLI-команда `search`
- анализ локального HTML-файла, URL или домена
- эвристическое определение ниши по SEO-сигналам страницы
- извлечение title, meta description, headings, links, keywords
- сравнение целевой страницы с конкурентами
- генерация SEO-core / keyword opportunities
- прямой поиск по ключевой фразе через SERP provider
- query-driven competitor discovery из SERP
- поддержка `geo`, `language`, `device`, `search_engine`
- сохранение до 10 SERP результатов и выбор primary top-5 shortlist
- page type classification для target / SERP / competitors
- bounded crawl mode для target site с `--page-limit`
- вывод в `text` и `json`
- загрузка списка конкурентов из JSON через `--serp-file`

## Что пока не реализовано

- реальный SERP crawling из Google / Perplexity API
- LLM-based semantic scoring
- кластеризация на уровне всего сайта
- экспорт в CSV / Google Sheets / database
- async crawling и очередь задач

## Структура проекта

```text
agentic-search-optimization-engine/
├── main.py
├── pyproject.toml
├── README.md
├── SOW.md
├── ARCHITECTURE.md
├── TODO.md
├── seo_agent_cli/
│   ├── __init__.py
│   ├── __main__.py
│   ├── analyzer.py
│   ├── cli.py
│   ├── crawler.py
│   ├── extractors.py
│   ├── heuristics.py
│   ├── models.py
│   ├── reporters.py
│   ├── search.py
│   └── serp.py
└── tests/
	├── fixtures/
	├── test_analyzer.py
	├── test_cli.py
	└── test_extractors.py
```

## Требования

- Python `>= 3.14`
- В текущем MVP внешние зависимости не нужны

## Быстрый старт

Из корня проекта:

```bash
cd /c/dev/agentic-search-optimization-engine
python -m unittest discover -s tests -v
python main.py analyze --site tests/fixtures/target_site.html --competitor tests/fixtures/competitor_agency.html --competitor tests/fixtures/competitor_content.html --max-core 10 --format text
python main.py search --query "купить машину украина" --top 5 --format text
```

## Примеры использования

### 1. Анализ локального HTML

```bash
python main.py analyze \
  --site tests/fixtures/target_site.html \
  --competitor tests/fixtures/competitor_agency.html \
  --competitor tests/fixtures/competitor_content.html \
  --format text
```

### 2. Анализ с JSON-выводом

```bash
python main.py analyze \
  --site tests/fixtures/target_site.html \
  --competitor tests/fixtures/competitor_agency.html \
  --format json
```

### 3. Конкуренты через `--serp-file`

```bash
python main.py analyze \
  --site tests/fixtures/target_site.html \
  --serp-file tests/fixtures/serp_results.json \
  --max-competitors 5 \
  --max-core 15
```

### 4. Прямой поиск по ключевой фразе

Пример:

```bash
python main.py search \
  --query "купить машину украина" \
  --top 5 \
  --format text
```

JSON-режим:

```bash
python main.py search \
  --query "купить машину украина" \
  --top 5 \
  --format json
```

Если нужен дополнительный анализ найденных страниц:

```bash
python main.py search \
  --query "купить машину украина" \
  --top 5 \
  --analyze-pages \
  --format text
```

### 5. Offline test mode для поиска

```bash
python main.py search \
  --query "купить машину украина" \
  --provider file \
  --serp-source tests/fixtures/duckduckgo_search_results.html \
  --top 3 \
  --format text
```

### 6. Query-driven analysis по ключевой фразе

Если у тебя есть целевой сайт и нужно автоматически подтянуть конкурентов из SERP по ключу:

```bash
python main.py analyze \
  --site tests/fixtures/target_site.html \
  --query "купить машину украина" \
  --provider file \
  --serp-source tests/fixtures/duckduckgo_search_results.html \
  --geo ua \
  --language uk \
  --device mobile \
  --search-engine google \
  --max-competitors 5 \
  --max-core 10 \
  --format text
```

### 7. Bounded crawl mode для target site

```bash
python main.py analyze \
  --site tests/fixtures/target_site.html \
  --crawl-site \
  --page-limit 3 \
  --format text
```

Этот режим берёт seed page и анализирует ограниченное число внутренних ссылок.

Файл `serp_results.json` должен содержать массив строк или объектов с полем `url`, `domain` или `source`.

Пример:

```json
[
  "https://example.com",
  { "url": "https://competitor.example" },
  { "source": "tests/fixtures/competitor_agency.html" }
]
```

## Контракт результата

CLI возвращает:

- `niche_hypotheses` — 2–3 гипотезы ниши
- `target` — on-page SEO сигналы целевой страницы
- `search_result` — SERP context и preserved/primary results при `--query`
- `competitors` — анализ пересечений и gaps по конкурентам
- `crawled_pages` — дополнительные страницы target site при `--crawl-site`
- `seo_core` — итоговое SEO-ядро с полями:
  - `term`
  - `cluster`
  - `intent`
  - `priority`
  - `source`
  - `competitor_count`
  - `target_score`
  - `competitor_score`
  - `supporting_terms`
  - `rationale`

## Текущее позиционирование MVP

Это **эвристический CLI-агент**, а не финальный production SEO engine. Он полезен для:

- прототипирования пайплайна
- проверки формата результата
- быстрой локальной проверки HTML-страниц
- query-driven competitor discovery
- подготовки к следующему этапу: richer SERP APIs + LLM + persistence

## Следующие шаги

См. [`SOW.md`](SOW.md), [`ARCHITECTURE.md`](ARCHITECTURE.md) и [`TODO.md`](TODO.md).
