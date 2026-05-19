"""Verify build_server registers the right tools/resources/prompts."""
import httpx
import pytest

from arxiv_mcp.arxiv_client import ArxivClient
from arxiv_mcp.cache import Cache
from arxiv_mcp.library import Library
from arxiv_mcp.server import build_server
from arxiv_mcp.services import Services
from arxiv_mcp.server.resources import parse_uri, uri_for


def _services(sample_feed: str) -> Services:
    transport = httpx.MockTransport(lambda req: httpx.Response(200, text=sample_feed))
    return Services(
        client=ArxivClient(client=httpx.AsyncClient(transport=transport)),
        cache=Cache(),
        library=Library(),
    )


def test_uri_round_trip() -> None:
    uri = uri_for("cs/0501013")
    assert parse_uri(uri) == "cs/0501013"
    assert parse_uri("not-a-uri") is None


@pytest.mark.asyncio
async def test_build_server_registers_all_handlers(sample_feed: str) -> None:
    services = _services(sample_feed)
    server, services = build_server(services=services)
    handler_names = {t.__name__ for t in server.request_handlers}
    assert {
        "ListToolsRequest",
        "CallToolRequest",
        "ListResourcesRequest",
        "ReadResourceRequest",
        "ListPromptsRequest",
        "GetPromptRequest",
    } <= handler_names
    await services.aclose()


@pytest.mark.asyncio
async def test_list_tools_handler_returns_full_kit(sample_feed: str) -> None:
    from mcp import types

    services = _services(sample_feed)
    server, services = build_server(services=services)
    for req_type, handler in server.request_handlers.items():
        if req_type.__name__ == "ListToolsRequest":
            result = await handler(types.ListToolsRequest(method="tools/list"))
            names = {t.name for t in result.root.tools}
            assert {
                "search_papers", "get_paper", "find_related",
                "download_pdf", "extract_paper_text",
                "library_add", "library_list", "library_search",
                "library_remove", "library_update_notes",
            } == names
            break
    await services.aclose()


@pytest.mark.asyncio
async def test_list_prompts_handler_returns_three_prompts(sample_feed: str) -> None:
    from mcp import types

    services = _services(sample_feed)
    server, services = build_server(services=services)
    for req_type, handler in server.request_handlers.items():
        if req_type.__name__ == "ListPromptsRequest":
            result = await handler(types.ListPromptsRequest(method="prompts/list"))
            names = {p.name for p in result.root.prompts}
            assert names == {"summarize_paper", "literature_review", "compare_methods"}
            break
    await services.aclose()
