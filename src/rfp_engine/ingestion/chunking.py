"""Découpage des pages d'une pièce en blocs indexables, avec page de début et de fin.

La taille des blocs s'adapte à la longueur de la pièce ; une coupe se fait de préférence
juste avant un titre d'article, sinon en fin de paragraphe ou de phrase.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from rfp_engine.ingestion.loaders import Page

HEADING_PATTERN = re.compile(
    r"(?m)^((?:ARTICLE|CHAPITRE|SECTION|TITRE|LOT|ANNEXE|PARTIE|\d+(?:\.\d+){0,3}|[IVX]+\.)"
    r"\s*[:\-\.]?\s*[^\n]{3,90})$",
    re.IGNORECASE,
)
MIN_CHUNK_CHARS = 40
DEFAULT_SECTION = "Introduction / Préambule"


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    text: str
    section: str
    page_start: int
    page_end: int
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def page_label(self) -> str:
        if self.page_start == self.page_end:
            return f"p. {self.page_start}"
        return f"p. {self.page_start}-{self.page_end}"


def adaptive_sizes(total_len: int) -> tuple[int, int]:
    """(taille, recouvrement) : petits blocs pour une pièce courte, plus grands sinon."""
    if total_len < 12_000:
        return 600, 120
    if total_len < 60_000:
        return 950, 160
    return 1300, 220


def chunk_pages(
    pages: Sequence[Page],
    *,
    id_prefix: str,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[Chunk]:
    parts: list[str] = []
    spans: list[tuple[int, int, Page]] = []
    cursor = 0
    for page in pages:
        text = page.text.strip()
        if not text:
            continue
        parts.append(text)
        spans.append((cursor, cursor + len(text) + 2, page))
        cursor += len(text) + 2
    full_text = "\n\n".join(parts)
    total_len = len(full_text)
    if total_len == 0:
        return []

    if chunk_size is not None:
        size, overlap = chunk_size, chunk_overlap or int(chunk_size * 0.18)
    else:
        size, overlap = adaptive_sizes(total_len)

    def page_at(offset: int) -> Page:
        for start, end, page in spans:
            if start <= offset < end:
                return page
        return spans[-1][2]

    chunks: list[Chunk] = []
    section = DEFAULT_SECTION
    start = 0
    while start < total_len:
        end = min(start + size, total_len)
        if end < total_len:
            min_cut = start + int(size * 0.45)
            heading = HEADING_PATTERN.search(full_text, min_cut, end)
            if heading and heading.start() > min_cut:
                end = heading.start()
            else:
                split = max(
                    full_text.rfind("\n\n", min_cut, end),
                    full_text.rfind(". ", min_cut, end),
                    full_text.rfind("\n", min_cut, end),
                )
                if split != -1:
                    end = split + 1

        text = full_text[start:end].strip()
        headings = HEADING_PATTERN.findall(text)
        first_page, last_page = page_at(start), page_at(max(start, end - 1))
        if headings:
            section = headings[0].strip()[:85]
        elif first_page.label:
            section = first_page.label

        whole_document = start == 0 and end >= total_len  # pièce courte : bloc unique gardé
        if text and (len(text) >= MIN_CHUNK_CHARS or whole_document):
            chunks.append(
                Chunk(
                    chunk_id=f"{id_prefix}#{len(chunks) + 1:03d}",
                    text=text,
                    section=section,
                    page_start=first_page.number,
                    page_end=last_page.number,
                )
            )
        if end >= total_len:
            break
        start = max(end - overlap, start + 1)
    return chunks
