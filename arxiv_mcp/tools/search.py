"""MCP tools for searching and fetching arXiv papers."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from ..logging import get_logger
from ..schemas import Paper, SearchQuery, SearchResult
from ..services import Services


log = get_logger(__name__)


SEARCH_PAPERS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "query": {
            "type": "string",
            "description": "Free-text search query (matches title, abstract, authors).",
        },
        "categories": {
            "type": "array",
            "items": {"type": "string"},
            "description": "arXiv category codes (e.g. 'cs.LG', 'stat.ML'). ANDed with the query.",
            "default": [],
        },
        "authors": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Author names; ANDed with the query.",
            "default": [],
        },
        "published_after": {
            "type": "string",
            "format": "date",
            "description": "Only papers submitted on or after this date (YYYY-MM-DD).",
        },
        "published_before": {
            "type": "string",
            "format": "date",
            "description": "Only papers submitted on or before this date (YYYY-MM-DD).",
        },
        "max_results": {
            "type": "integer",
            "minimum": 1,
            "maximum": 100,
            "default": 10,
        },
        "sort_by": {
            "type": "string",
            "enum": ["relevance", "lastUpdatedDate", "submittedDate"],
            "default": "relevance",
        },
        "sort_order": {
            "type": "string",
            "enum": ["ascending", "descending"],
            "default": "descending",
        },
        "no_cache": {
            "type": "boolean",
            "default": False,
            "description": "Bypass the on-disk search cache.",
        },
    },
    "required": ["query"],
}


GET_PAPER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "arxiv_id": {
            "type": "string",
            "description": "arXiv identifier, e.g. '2401.12345' or 'cs/0501013'.",
        }
    },
    "required": ["arxiv_id"],
}


FIND_RELATED_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "arxiv_id": {"type": "string"},
        "max_results": {"type": "integer", "minimum": 1, "maximum": 25, "default": 5},
    },
    "required": ["arxiv_id"],
}


async def search_papers(args: dict[str, Any], *, services: Services) -> SearchResult:
    query = _build_query(args)
    if not args.get("no_cache", False):
        cached = await services.cache.get_search(query)
        if cached is not None:
            return cached

    total, papers = await services.client.search(query)
    result = SearchResult(query=query, total_results=total, papers=papers)
    await services.cache.put_search(result)
    for p in papers:
        await services.cache.put_paper(p)
    return result


async def get_paper(args: dict[str, Any], *, services: Services) -> Paper:
    arxiv_id = args["arxiv_id"].strip()
    cached = await services.cache.get_paper(arxiv_id)
    if cached is not None:
        return cached
    paper = await services.client.get_by_id(arxiv_id)
    if paper is None:
        raise ValueError(f"paper {arxiv_id!r} not found")
    await services.cache.put_paper(paper)
    return paper


async def find_related(args: dict[str, Any], *, services: Services) -> SearchResult:
    """No-LLM baseline: papers in the seed's primary category by overlapping authors.

    Falls back to category-only when there are no other papers by the
    same authors recently. The intent is a useful, fast, deterministic
    seed list — the MCP host can re-rank with the model if it wants.
    """
    seed = await get_paper({"arxiv_id": args["arxiv_id"]}, services=services)
    n = int(args.get("max_results", 5))

    queries: list[SearchQuery] = []
    if seed.authors:
        queries.append(
            SearchQuery(
                query="",
                authors=[a.name for a in seed.authors[:3]],
                categories=[seed.primary_category] if seed.primary_category else [],
                max_results=n,
                sort_by="submittedDate",
            )
        )
    if seed.primary_category:
        queries.append(
            SearchQuery(
                query=seed.title,
                categories=[seed.primary_category],
                max_results=n,
                sort_by="relevance",
            )
        )

    seen: set[str] = {seed.arxiv_id}
    related: list[Paper] = []
    last_query: SearchQuery | None = None
    for q in queries:
        last_query = q
        _, papers = await services.client.search(q)
        for p in papers:
            if p.arxiv_id in seen:
                continue
            seen.add(p.arxiv_id)
            related.append(p)
            if len(related) >= n:
                break
        if len(related) >= n:
            break

    query_payload = last_query or SearchQuery(query=seed.title, max_results=n)
    return SearchResult(query=query_payload, total_results=len(related), papers=related)


def _build_query(args: dict[str, Any]) -> SearchQuery:
    return SearchQuery(
        query=args["query"],
        categories=list(args.get("categories", [])),
        authors=list(args.get("authors", [])),
        published_after=_parse_date(args.get("published_after")),
        published_before=_parse_date(args.get("published_before")),
        max_results=int(args.get("max_results", 10)),
        sort_by=args.get("sort_by", "relevance"),
        sort_order=args.get("sort_order", "descending"),
    )


def _parse_date(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))
