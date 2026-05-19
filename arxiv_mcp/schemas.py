"""Pydantic models shared across the client, library, and MCP tools."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


SortBy = Literal["relevance", "lastUpdatedDate", "submittedDate"]
SortOrder = Literal["ascending", "descending"]


class Author(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    affiliation: str | None = None


class Paper(BaseModel):
    """A single paper as returned by the arXiv Atom feed.

    The ``arxiv_id`` is the canonical identifier (e.g. ``2401.12345``);
    the older numeric ids without category prefixes are also accepted.
    """

    model_config = ConfigDict(extra="forbid")

    arxiv_id: str
    version: int | None = None
    title: str
    summary: str
    authors: list[Author] = Field(default_factory=list)
    primary_category: str | None = None
    categories: list[str] = Field(default_factory=list)
    published: datetime | None = None
    updated: datetime | None = None
    pdf_url: str | None = None
    abs_url: str | None = None
    doi: str | None = None
    comment: str | None = None

    @property
    def short_id(self) -> str:
        return self.arxiv_id


class SearchQuery(BaseModel):
    """Arguments to the arXiv search API."""

    model_config = ConfigDict(extra="forbid")

    query: str
    categories: list[str] = Field(default_factory=list)
    authors: list[str] = Field(default_factory=list)
    published_after: datetime | None = None
    published_before: datetime | None = None
    max_results: int = 10
    start: int = 0
    sort_by: SortBy = "relevance"
    sort_order: SortOrder = "descending"

    def cache_key(self) -> str:
        """Stable hash of the query for cache lookups."""
        from hashlib import sha1

        payload = self.model_dump_json().encode()
        return sha1(payload).hexdigest()[:24]


class SearchResult(BaseModel):
    """Top-level wrapper around a search response."""

    model_config = ConfigDict(extra="forbid")

    query: SearchQuery
    total_results: int = 0
    papers: list[Paper] = Field(default_factory=list)
    cache_hit: bool = False
    fetched_at: datetime = Field(default_factory=datetime.utcnow)


class LibraryEntry(BaseModel):
    """A paper saved into the local library, plus metadata the user added."""

    model_config = ConfigDict(extra="forbid")

    paper: Paper
    tags: list[str] = Field(default_factory=list)
    notes: str = ""
    added_at: datetime = Field(default_factory=datetime.utcnow)
    pdf_cached: bool = False
