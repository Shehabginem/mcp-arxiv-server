"""Construct the MCP server with every tool, resource, and prompt registered.

The MCP Python SDK uses a decorator-based registration model: handlers
for list_tools / call_tool / list_resources / read_resource /
list_prompts / get_prompt are registered against the ``Server``
instance and dispatched by the SDK's protocol loop.
"""
from __future__ import annotations

import json
from typing import Any

from mcp import types
from mcp.server import Server

from .. import __version__
from ..logging import get_logger
from ..services import Services
from ..tools import (
    DOWNLOAD_PDF_SCHEMA,
    EXTRACT_TEXT_SCHEMA,
    FIND_RELATED_SCHEMA,
    GET_PAPER_SCHEMA,
    LIBRARY_ADD_SCHEMA,
    LIBRARY_LIST_SCHEMA,
    LIBRARY_REMOVE_SCHEMA,
    LIBRARY_SEARCH_SCHEMA,
    LIBRARY_UPDATE_NOTES_SCHEMA,
    SEARCH_PAPERS_SCHEMA,
    download_pdf,
    extract_paper_text,
    find_related,
    get_paper,
    library_add,
    library_list,
    library_remove,
    library_search,
    library_update_notes,
    search_papers,
)
from .prompts import PROMPT_DEFINITIONS, render_prompt
from .resources import URI_SCHEME, parse_uri, render_resource, uri_for


log = get_logger(__name__)


SERVER_NAME = "mcp-arxiv-server"


def _tool_specs() -> list[types.Tool]:
    return [
        types.Tool(
            name="search_papers",
            description="Search arXiv. Supports category, author, date-range filters; cached on disk.",
            inputSchema=SEARCH_PAPERS_SCHEMA,
        ),
        types.Tool(
            name="get_paper",
            description="Fetch a single arXiv paper's full metadata by id (e.g. '2401.12345').",
            inputSchema=GET_PAPER_SCHEMA,
        ),
        types.Tool(
            name="find_related",
            description="Deterministic baseline of related papers (overlapping authors, same primary category).",
            inputSchema=FIND_RELATED_SCHEMA,
        ),
        types.Tool(
            name="download_pdf",
            description="Download a paper's PDF to the local cache.",
            inputSchema=DOWNLOAD_PDF_SCHEMA,
        ),
        types.Tool(
            name="extract_paper_text",
            description="Extract text from a cached PDF (auto-downloads by default). Supports page ranges and a char cap.",
            inputSchema=EXTRACT_TEXT_SCHEMA,
        ),
        types.Tool(
            name="library_add",
            description="Save a paper to the local SQLite library with tags and notes.",
            inputSchema=LIBRARY_ADD_SCHEMA,
        ),
        types.Tool(
            name="library_list",
            description="List saved library entries, optionally filtered by tags (AND semantics).",
            inputSchema=LIBRARY_LIST_SCHEMA,
        ),
        types.Tool(
            name="library_search",
            description="Full-text search (FTS5) over saved titles, abstracts, and notes.",
            inputSchema=LIBRARY_SEARCH_SCHEMA,
        ),
        types.Tool(
            name="library_update_notes",
            description="Replace the notes for a saved paper; the FTS index is updated atomically.",
            inputSchema=LIBRARY_UPDATE_NOTES_SCHEMA,
        ),
        types.Tool(
            name="library_remove",
            description="Remove a paper (and its tags + FTS entry) from the library.",
            inputSchema=LIBRARY_REMOVE_SCHEMA,
        ),
    ]


# Dispatch table keeps server.app readable; each tool function takes
# (args, *, services) and returns a serializable result.
_TOOL_DISPATCH = {
    "search_papers": search_papers,
    "get_paper": get_paper,
    "find_related": find_related,
    "download_pdf": download_pdf,
    "extract_paper_text": extract_paper_text,
    "library_add": library_add,
    "library_list": library_list,
    "library_search": library_search,
    "library_update_notes": library_update_notes,
    "library_remove": library_remove,
}


def build_server(services: Services | None = None) -> tuple[Server, Services]:
    services = services or Services()
    server = Server(SERVER_NAME, version=__version__)

    @server.list_tools()
    async def _list_tools() -> list[types.Tool]:
        return _tool_specs()

    @server.call_tool()
    async def _call_tool(name: str, arguments: dict[str, Any] | None) -> list[types.TextContent]:
        handler = _TOOL_DISPATCH.get(name)
        if handler is None:
            raise ValueError(f"unknown tool: {name!r}")
        result = await handler(arguments or {}, services=services)
        return [types.TextContent(type="text", text=_to_json(result))]

    @server.list_resources()
    async def _list_resources() -> list[types.Resource]:
        entries = await services.library.list_entries(limit=200)
        return [
            types.Resource(
                uri=uri_for(e.paper.arxiv_id),
                name=e.paper.title[:80],
                description=(e.paper.summary or "")[:240],
                mimeType="text/markdown",
            )
            for e in entries
        ]

    @server.read_resource()
    async def _read_resource(uri: str) -> str:
        arxiv_id = parse_uri(str(uri))
        if not arxiv_id:
            raise ValueError(f"unsupported uri scheme (expected {URI_SCHEME}...): {uri!r}")
        entry = await services.library.get(arxiv_id)
        if entry is None:
            raise ValueError(f"paper {arxiv_id!r} is not in the library")
        return await render_resource(entry, services=services)

    @server.list_prompts()
    async def _list_prompts() -> list[types.Prompt]:
        return [_prompt_from_definition(d) for d in PROMPT_DEFINITIONS]

    @server.get_prompt()
    async def _get_prompt(name: str, arguments: dict[str, str] | None) -> types.GetPromptResult:
        messages = render_prompt(name, dict(arguments or {}))
        return types.GetPromptResult(
            description=next(
                (d["description"] for d in PROMPT_DEFINITIONS if d["name"] == name),
                "",
            ),
            messages=[
                types.PromptMessage(
                    role=m["role"],
                    content=types.TextContent(type="text", text=m["content"]["text"]),
                )
                for m in messages
            ],
        )

    return server, services


def _prompt_from_definition(d: dict[str, Any]) -> types.Prompt:
    return types.Prompt(
        name=d["name"],
        description=d["description"],
        arguments=[
            types.PromptArgument(
                name=a["name"],
                description=a.get("description", ""),
                required=bool(a.get("required", False)),
            )
            for a in d.get("arguments", [])
        ],
    )


def _to_json(value: Any) -> str:
    """Serialize tool results to JSON, with Pydantic models supported."""
    if hasattr(value, "model_dump_json"):
        return value.model_dump_json(indent=2)
    if isinstance(value, list) and value and hasattr(value[0], "model_dump"):
        return json.dumps([v.model_dump(mode="json") for v in value], indent=2, default=str)
    return json.dumps(value, indent=2, default=str)
