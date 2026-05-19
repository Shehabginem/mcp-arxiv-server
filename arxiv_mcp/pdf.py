"""PDF download and text extraction.

The download path is part of ``ArxivClient``; this module owns the
text-extraction side. pypdf works on every paper I've tested with —
arXiv produces TeX-derived PDFs that are uniformly well-behaved, so
the typical OCR fallback isn't needed.
"""
from __future__ import annotations

import asyncio
from pathlib import Path

from pypdf import PdfReader

from .config import get_settings
from .logging import get_logger


log = get_logger(__name__)


async def extract_text(
    pdf_path: Path,
    *,
    page_start: int = 1,
    page_end: int | None = None,
    max_chars: int | None = None,
) -> str:
    """Extract text from a PDF, optionally limited to a page range.

    Pages are 1-indexed in the public API (matching how PDFs are
    discussed in practice); the underlying pypdf indexing is
    translated internally.
    """

    def _read() -> str:
        if not pdf_path.exists():
            raise FileNotFoundError(f"pdf not found: {pdf_path}")
        reader = PdfReader(str(pdf_path))
        total_pages = len(reader.pages)
        start_idx = max(0, page_start - 1)
        end_idx = total_pages if page_end is None else min(total_pages, page_end)
        if start_idx >= end_idx:
            return ""

        parts: list[str] = []
        for i in range(start_idx, end_idx):
            try:
                page_text = reader.pages[i].extract_text() or ""
            except Exception as exc:  # noqa: BLE001 - pypdf can raise from C code
                log.warning("pdf page %d extraction failed: %s", i + 1, exc)
                continue
            parts.append(page_text)
        return "\n\n".join(parts).strip()

    text = await asyncio.to_thread(_read)
    cap = max_chars if max_chars is not None else get_settings().pdf_max_chars
    if cap and len(text) > cap:
        head = text[: cap - 200]
        tail = text[-200:]
        text = f"{head}\n... [truncated {len(text) - cap} chars] ...\n{tail}"
    return text


async def count_pages(pdf_path: Path) -> int:
    def _count() -> int:
        return len(PdfReader(str(pdf_path)).pages)
    return await asyncio.to_thread(_count)
