"""MCP tools for the local SQLite library."""
from __future__ import annotations

from typing import Any

from ..logging import get_logger
from ..schemas import LibraryEntry
from ..services import Services
from .search import get_paper


log = get_logger(__name__)


LIBRARY_ADD_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "arxiv_id": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}, "default": []},
        "notes": {"type": "string", "default": ""},
    },
    "required": ["arxiv_id"],
}


LIBRARY_LIST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "tags": {
            "type": "array",
            "items": {"type": "string"},
            "default": [],
            "description": "Filter to entries that have ALL listed tags.",
        },
        "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
        "offset": {"type": "integer", "minimum": 0, "default": 0},
    },
}


LIBRARY_SEARCH_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "query": {
            "type": "string",
            "description": "FTS5 query over title, abstract, and saved notes.",
        },
        "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
    },
    "required": ["query"],
}


LIBRARY_REMOVE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"arxiv_id": {"type": "string"}},
    "required": ["arxiv_id"],
}


LIBRARY_UPDATE_NOTES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "arxiv_id": {"type": "string"},
        "notes": {"type": "string"},
    },
    "required": ["arxiv_id", "notes"],
}


async def library_add(args: dict[str, Any], *, services: Services) -> LibraryEntry:
    arxiv_id = args["arxiv_id"].strip()
    paper = await get_paper({"arxiv_id": arxiv_id}, services=services)
    return await services.library.add(
        paper,
        tags=list(args.get("tags", []) or []),
        notes=str(args.get("notes", "") or ""),
        pdf_cached=services.cache.has_pdf(arxiv_id),
    )


async def library_list(args: dict[str, Any], *, services: Services) -> list[LibraryEntry]:
    return await services.library.list_entries(
        tags=list(args.get("tags", []) or []) or None,
        limit=int(args.get("limit", 50)),
        offset=int(args.get("offset", 0)),
    )


async def library_search(args: dict[str, Any], *, services: Services) -> list[LibraryEntry]:
    return await services.library.search(
        str(args["query"]), limit=int(args.get("limit", 20))
    )


async def library_remove(args: dict[str, Any], *, services: Services) -> dict[str, bool]:
    removed = await services.library.remove(str(args["arxiv_id"]).strip())
    return {"removed": removed}


async def library_update_notes(args: dict[str, Any], *, services: Services) -> dict[str, bool]:
    updated = await services.library.update_notes(
        str(args["arxiv_id"]).strip(), str(args["notes"])
    )
    return {"updated": updated}
