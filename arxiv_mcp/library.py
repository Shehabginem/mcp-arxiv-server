"""SQLite-backed local library with FTS5 full-text search.

Schema:

    papers       one row per saved paper; metadata as JSON blob + extracted
                 indexable fields for fast filtering
    tags         many-to-many: (arxiv_id, tag)
    papers_fts   FTS5 virtual table mirroring (arxiv_id, title, summary, notes)

FTS5 ships in stock SQLite on every platform Python ships on; the
migration in ``_apply_schema`` is idempotent so existing libraries
upgrade in place.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

import aiosqlite

from .config import get_settings
from .logging import get_logger
from .schemas import LibraryEntry, Paper


log = get_logger(__name__)


_SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
    arxiv_id   TEXT PRIMARY KEY,
    title      TEXT NOT NULL,
    summary    TEXT NOT NULL DEFAULT '',
    primary_category TEXT,
    notes      TEXT NOT NULL DEFAULT '',
    added_at   TEXT NOT NULL,
    pdf_cached INTEGER NOT NULL DEFAULT 0,
    raw        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tags (
    arxiv_id   TEXT NOT NULL,
    tag        TEXT NOT NULL,
    PRIMARY KEY (arxiv_id, tag),
    FOREIGN KEY (arxiv_id) REFERENCES papers(arxiv_id) ON DELETE CASCADE
);

CREATE VIRTUAL TABLE IF NOT EXISTS papers_fts USING fts5(
    arxiv_id UNINDEXED,
    title,
    summary,
    notes,
    content=''
);

CREATE INDEX IF NOT EXISTS tags_tag_idx ON tags(tag);
"""


class Library:
    """Async wrapper over aiosqlite + FTS5."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or get_settings().library_db
        self._initialized = False

    async def initialize(self) -> None:
        if self._initialized:
            return
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("PRAGMA foreign_keys = ON;")
            await db.executescript(_SCHEMA)
            await db.commit()
        self._initialized = True

    async def add(
        self,
        paper: Paper,
        *,
        tags: list[str] | None = None,
        notes: str = "",
        pdf_cached: bool = False,
    ) -> LibraryEntry:
        await self.initialize()
        tags = tags or []
        added_at = datetime.utcnow().isoformat()
        raw = paper.model_dump_json()

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("PRAGMA foreign_keys = ON;")
            await db.execute(
                """
                INSERT INTO papers (arxiv_id, title, summary, primary_category, notes,
                                    added_at, pdf_cached, raw)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(arxiv_id) DO UPDATE SET
                    title=excluded.title,
                    summary=excluded.summary,
                    primary_category=excluded.primary_category,
                    notes=excluded.notes,
                    pdf_cached=excluded.pdf_cached,
                    raw=excluded.raw;
                """,
                (paper.arxiv_id, paper.title, paper.summary, paper.primary_category,
                 notes, added_at, int(pdf_cached), raw),
            )
            await db.execute("DELETE FROM tags WHERE arxiv_id = ?;", (paper.arxiv_id,))
            if tags:
                await db.executemany(
                    "INSERT OR IGNORE INTO tags (arxiv_id, tag) VALUES (?, ?);",
                    [(paper.arxiv_id, t) for t in tags],
                )

            # Rebuild this paper's FTS rows (delete + insert keeps it idempotent).
            await db.execute(
                "DELETE FROM papers_fts WHERE arxiv_id = ?;", (paper.arxiv_id,)
            )
            await db.execute(
                "INSERT INTO papers_fts (arxiv_id, title, summary, notes) VALUES (?, ?, ?, ?);",
                (paper.arxiv_id, paper.title, paper.summary, notes),
            )
            await db.commit()

        return LibraryEntry(
            paper=paper, tags=tags, notes=notes, pdf_cached=pdf_cached
        )

    async def update_notes(self, arxiv_id: str, notes: str) -> bool:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            cur = await db.execute(
                "UPDATE papers SET notes = ? WHERE arxiv_id = ?;",
                (notes, arxiv_id),
            )
            if cur.rowcount == 0:
                return False
            await db.execute(
                "DELETE FROM papers_fts WHERE arxiv_id = ?;", (arxiv_id,)
            )
            # Repopulate notes column in FTS from the canonical row.
            row = await (await db.execute(
                "SELECT title, summary FROM papers WHERE arxiv_id = ?;", (arxiv_id,)
            )).fetchone()
            if row is not None:
                await db.execute(
                    "INSERT INTO papers_fts (arxiv_id, title, summary, notes) VALUES (?, ?, ?, ?);",
                    (arxiv_id, row[0], row[1], notes),
                )
            await db.commit()
        return True

    async def remove(self, arxiv_id: str) -> bool:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("PRAGMA foreign_keys = ON;")
            cur = await db.execute("DELETE FROM papers WHERE arxiv_id = ?;", (arxiv_id,))
            await db.execute("DELETE FROM papers_fts WHERE arxiv_id = ?;", (arxiv_id,))
            await db.commit()
            return cur.rowcount > 0

    async def get(self, arxiv_id: str) -> LibraryEntry | None:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            row = await (await db.execute(
                """SELECT arxiv_id, notes, added_at, pdf_cached, raw FROM papers
                   WHERE arxiv_id = ?;""",
                (arxiv_id,),
            )).fetchone()
            if row is None:
                return None
            tag_rows = await (await db.execute(
                "SELECT tag FROM tags WHERE arxiv_id = ? ORDER BY tag;", (arxiv_id,)
            )).fetchall()
        paper = Paper.model_validate(json.loads(row[4]))
        return LibraryEntry(
            paper=paper,
            tags=[t[0] for t in tag_rows],
            notes=row[1],
            added_at=datetime.fromisoformat(row[2]),
            pdf_cached=bool(row[3]),
        )

    async def list_entries(
        self,
        *,
        tags: list[str] | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[LibraryEntry]:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            if tags:
                placeholders = ",".join("?" for _ in tags)
                sql = f"""
                    SELECT p.arxiv_id FROM papers p
                    WHERE p.arxiv_id IN (
                        SELECT arxiv_id FROM tags
                        WHERE tag IN ({placeholders})
                        GROUP BY arxiv_id
                        HAVING COUNT(DISTINCT tag) = ?
                    )
                    ORDER BY p.added_at DESC
                    LIMIT ? OFFSET ?;
                """
                rows = await (await db.execute(
                    sql, (*tags, len(tags), limit, offset)
                )).fetchall()
            else:
                rows = await (await db.execute(
                    "SELECT arxiv_id FROM papers ORDER BY added_at DESC LIMIT ? OFFSET ?;",
                    (limit, offset),
                )).fetchall()

        out: list[LibraryEntry] = []
        for (arxiv_id,) in rows:
            entry = await self.get(arxiv_id)
            if entry is not None:
                out.append(entry)
        return out

    async def search(self, query: str, *, limit: int = 20) -> list[LibraryEntry]:
        """Full-text search over title + summary + notes."""
        await self.initialize()
        if not query.strip():
            return []
        # FTS5's MATCH syntax — escape any stray double quotes by doubling them.
        safe = query.replace('"', '""')
        async with aiosqlite.connect(self.db_path) as db:
            rows = await (await db.execute(
                """SELECT arxiv_id FROM papers_fts
                   WHERE papers_fts MATCH ?
                   ORDER BY rank
                   LIMIT ?;""",
                (safe, limit),
            )).fetchall()

        out: list[LibraryEntry] = []
        for (arxiv_id,) in rows:
            entry = await self.get(arxiv_id)
            if entry is not None:
                out.append(entry)
        return out

    async def all_tags(self) -> list[tuple[str, int]]:
        """Return (tag, count) tuples ordered by count desc."""
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            rows = await (await db.execute(
                "SELECT tag, COUNT(*) FROM tags GROUP BY tag ORDER BY 2 DESC, 1;"
            )).fetchall()
        return [(r[0], r[1]) for r in rows]

    async def mark_pdf_cached(self, arxiv_id: str, cached: bool) -> None:
        await self.initialize()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE papers SET pdf_cached = ? WHERE arxiv_id = ?;",
                (int(cached), arxiv_id),
            )
            await db.commit()
