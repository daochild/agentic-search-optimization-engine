from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urlparse


STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how", "in", "is",
    "it", "of", "on", "or", "that", "the", "this", "to", "was", "were", "with", "your",
    "you", "we", "our", "us", "into", "via", "using", "used", "about", "than", "then", "them",
    "его", "ее", "их", "или", "как", "для", "при", "это", "эти", "так", "без", "под", "над",
    "the", "что", "чтобы", "если", "все", "они", "она", "оно", "мы", "вы", "на", "по", "из",
    "к", "ко", "от", "до", "за", "не", "но", "да", "ли", "же", "о", "об", "у", "я", "ты",
    "он", "с", "со", "а", "и", "в", "во", "site", "home", "page", "more",
}

WORD_PATTERN = re.compile(r"[A-Za-zА-Яа-я0-9][A-Za-zА-Яа-я0-9\-]{1,}")
VISIBLE_TEXT_BLACKLIST = {"script", "style", "noscript"}


@dataclass(slots=True)
class ExtractedSeoSignals:
    title: str
    meta_description: str
    meta_keywords: list[str]
    headings: list[str]
    links: list[str]
    language: str | None
    keyword_scores: dict[str, float]
    has_ai_images: bool | None = None
    ai_content_disclosure: str | None = None
    has_ai_generated_text: bool | None = None


class _SeoHtmlParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._title_active = False
        self._heading_tag: str | None = None
        self._hidden_stack: list[str] = []
        self._title_parts: list[str] = []
        self._body_parts: list[str] = []
        self._headings: list[str] = []
        self._links: list[str] = []
        self._meta_description = ""
        self._meta_keywords = ""
        self._language: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name.lower(): (value or "") for name, value in attrs}
        lowered = tag.lower()

        if lowered in VISIBLE_TEXT_BLACKLIST:
            self._hidden_stack.append(lowered)
            return

        if lowered == "html" and attributes.get("lang"):
            self._language = attributes["lang"]
        elif lowered == "title":
            self._title_active = True
        elif lowered in {"h1", "h2", "h3"}:
            self._heading_tag = lowered
        elif lowered == "meta":
            name = attributes.get("name", "").lower()
            if name == "description":
                self._meta_description = attributes.get("content", "").strip()
            elif name == "keywords":
                self._meta_keywords = attributes.get("content", "").strip()
        elif lowered == "a" and attributes.get("href"):
            self._links.append(attributes["href"].strip())

    def handle_endtag(self, tag: str) -> None:
        lowered = tag.lower()
        if lowered in VISIBLE_TEXT_BLACKLIST and self._hidden_stack:
            self._hidden_stack.pop()
        elif lowered == "title":
            self._title_active = False
        elif lowered in {"h1", "h2", "h3"}:
            self._heading_tag = None

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if not text or self._hidden_stack:
            return
        if self._title_active:
            self._title_parts.append(text)
            return
        if self._heading_tag:
            self._headings.append(text)
        self._body_parts.append(text)

    def export(self) -> ExtractedSeoSignals:
        title = " ".join(self._title_parts).strip()
        meta_keywords = [part.strip() for part in self._meta_keywords.split(",") if part.strip()]
        keyword_scores = build_keyword_scores(
            title=title,
            meta_description=self._meta_description,
            meta_keywords=meta_keywords,
            headings=self._headings,
            body_text=" ".join(self._body_parts),
            links=self._links,
        )
        has_ai_images = self._detect_ai_images()
        ai_disclosure = self._detect_ai_disclosure()
        has_ai_generated_text = self._detect_ai_generated_text()
        return ExtractedSeoSignals(
            title=title,
            meta_description=self._meta_description,
            meta_keywords=meta_keywords,
            headings=self._headings,
            links=self._links,
            language=self._language,
            keyword_scores=keyword_scores,
            has_ai_images=has_ai_images,
            ai_content_disclosure=ai_disclosure,
            has_ai_generated_text=has_ai_generated_text,
        )

    def _detect_ai_images(self) -> bool | None:
        if not self._body_parts:
            return None
        body_text = " ".join(self._body_parts).lower()
        return "ai image" in body_text or "generated image" in body_text or "ai-generated image" in body_text

    def _detect_ai_disclosure(self) -> str | None:
        if not self._body_parts:
            return None
        body_text = " ".join(self._body_parts).lower()
        if "ai generated" in body_text or "ai-generated" in body_text or "automatically generated" in body_text:
            return "AI-generated content detected in source"
        return None

    def _detect_ai_generated_text(self) -> bool | None:
        if not self._body_parts:
            return None
        body_text = " ".join(self._body_parts).lower()
        return "ai generated text" in body_text or "llm-generated" in body_text

    def _detect_alt_text(self) -> list[str]:
        collected: list[str] = []
        for link in self._links:
            if "img" in link.lower():
                continue
            if "src" in link.lower():
                continue
            if not link.startswith("#"):
                continue
            collected.append(link)
        return collected



def extract_seo_signals(html: str) -> ExtractedSeoSignals:
    parser = _SeoHtmlParser()
    parser.feed(html)
    return parser.export()



def tokenize(text: str) -> list[str]:
    words = [match.group(0).lower() for match in WORD_PATTERN.finditer(text)]
    return [word for word in words if word not in STOPWORDS and not word.isdigit() and len(word) > 2]



def build_keyword_scores(
    *,
    title: str,
    meta_description: str,
    meta_keywords: list[str],
    headings: list[str],
    body_text: str,
    links: list[str],
) -> dict[str, float]:
    weights = Counter[str]()
    add_weighted_tokens(weights, tokenize(title), 5.0)
    add_weighted_tokens(weights, tokenize(meta_description), 2.5)
    add_weighted_tokens(weights, tokenize(" ".join(meta_keywords)), 4.0)
    add_weighted_tokens(weights, tokenize(" ".join(headings)), 3.5)
    add_weighted_tokens(weights, tokenize(body_text), 1.0)
    add_weighted_tokens(weights, extract_link_tokens(links), 1.5)

    add_weighted_phrases(weights, tokenize(title), 6.0)
    add_weighted_phrases(weights, tokenize(" ".join(headings)), 4.0)
    add_weighted_phrases(weights, tokenize(meta_description), 2.5)

    return {term: round(score, 2) for term, score in weights.items() if score >= 2.0}



def add_weighted_tokens(weights: Counter[str], tokens: list[str], weight: float) -> None:
    for token in tokens:
        weights[token] += weight



def add_weighted_phrases(weights: Counter[str], tokens: list[str], weight: float) -> None:
    for size in (2, 3):
        for index in range(len(tokens) - size + 1):
            phrase_tokens = tokens[index : index + size]
            if any(token in STOPWORDS for token in phrase_tokens):
                continue
            phrase = " ".join(phrase_tokens)
            weights[phrase] += weight



def extract_link_tokens(links: list[str]) -> list[str]:
    collected: list[str] = []
    for link in links:
        parsed = urlparse(link)
        path = parsed.path if parsed.scheme else link
        for part in re.split(r"[/_\-.?=&]+", path):
            token = part.strip().lower()
            if len(token) <= 2 or token in STOPWORDS or token.isdigit():
                continue
            collected.append(token)
    return collected

