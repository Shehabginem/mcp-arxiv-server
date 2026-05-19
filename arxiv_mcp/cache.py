"""On-disk cache for arXiv responses and downloaded PDFs.

Layout (under settings.cache_dir):

    searches/<key>.json       cached SearchResult payloads (TTL applied)
    papers/<id>.json          cached Paper metadata (no TTL — papers are stable)
    pdfs/<id>.pdf             cached PDF bytes

Cache keys for searches come from ``SearchQuery.cache_key()`` so the
identical (query, filters, paging, sort) hits the same entry. The
TTL is enforced on read — expired entries are deleted opportunistically.
"""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

from .config import get_settings
from .logging import get_logger
from .schemas import Paper, SearchQuery, SearchResult


log = get_logger(__name__)


class Cache:
    """Single-process cache; mutations are guarded by a lock per kind."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = (root or get_settings().cache_dir).resolve()
        self.searches_dir = self.root / "searches"
        self.papers_dir = self.root / "papers"
        self.pdfs_dir = self.root / "pdfs"
        for d in (self.searches_dir, self.papers_dir, self.pdfs_dir):
            d.mkdir(parents=True, exist_ok=True)
        self._search_lock = asyncio.Lock()
        self._paper_lock = asyncio.Lock()

    # ---------------- search results ----------------

    async def get_search(self, query: SearchQuery) -> SearchResult | None:
        path = self.searches_dir / f"{query.cache_key()}.json"
        if not path.exists():
            return None
        ttl = get_settings().search_cache_ttl
        if ttl > 0 and (time.time() - path.stat().st_mtime) > ttl:
            try:
                path.unlink()
            except OSError:
                pass
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            log.warning("corrupt search cache %s: %s", path, exc)
            return None
        result = SearchResult.model_validate(data)
        result.cache_hit = True
        return result

    async def put_search(self, result: SearchResult) -> None:
        path = self.searches_dir / f"{result.query.cache_key()}.json"
        async with self._search_lock:
            path.write_text(result.model_dump_json(indent=2), encoding="utf-8")

    # ---------------- paper metadata ----------------

    async def get_paper(self, arxiv_id: str) -> Paper | None:
        path = self.papers_dir / f"{_safe(arxiv_id)}.json"
        if not path.exists():
            return None
        try:
            return Paper.model_validate(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError) as exc:
            log.warning("corrupt paper cache %s: %s", path, exc)
            return None

    async def put_paper(self, paper: Paper) -> None:
        path = self.papers_dir / f"{_safe(paper.arxiv_id)}.json"
        async with self._paper_lock:
            path.write_text(paper.model_dump_json(indent=2), encoding="utf-8")

    # ---------------- PDFs ----------------

    def pdf_path_for(self, arxiv_id: str) -> Path:
        return self.pdfs_dir / f"{_safe(arxiv_id)}.pdf"

    def has_pdf(self, arxiv_id: str) -> bool:
        p = self.pdf_path_for(arxiv_id)
        return p.exists() and p.stat().st_size > 0

    def remove_pdf(self, arxiv_id: str) -> bool:
        p = self.pdf_path_for(arxiv_id)
        if not p.exists():
            return False
        try:
            p.unlink()
            return True
        except OSError:
            return False

    # ---------------- maintenance ----------------

    def clear(self) -> None:
        """Wipe every cached file. Useful for tests."""
        for d in (self.searches_dir, self.papers_dir, self.pdfs_dir):
            for f in d.iterdir():
                try:
                    f.unlink()
                except OSError:
                    pass


def _safe(arxiv_id: str) -> str:
    """Sanitize an arXiv id so it's safe as a filename."""
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in arxiv_id)
