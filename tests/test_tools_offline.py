"""Exercise the tool functions with a mocked HTTP transport."""
import httpx
import pytest

from arxiv_mcp.arxiv_client import ArxivClient
from arxiv_mcp.cache import Cache
from arxiv_mcp.library import Library
from arxiv_mcp.services import Services
from arxiv_mcp.tools import (
    get_paper,
    library_add,
    library_list,
    library_search,
    search_papers,
)


pytestmark = pytest.mark.asyncio


def _services(sample_feed: str) -> Services:
    transport = httpx.MockTransport(lambda req: httpx.Response(200, text=sample_feed))
    client = httpx.AsyncClient(transport=transport)
    arx = ArxivClient(client=client)
    return Services(client=arx, cache=Cache(), library=Library())


async def test_search_papers_round_trip(sample_feed: str) -> None:
    services = _services(sample_feed)
    result = await search_papers(
        {"query": "attention", "max_results": 5}, services=services
    )
    assert result.total_results == 2
    assert result.papers[0].arxiv_id == "2401.12345"

    # Second call should hit the cache.
    again = await search_papers(
        {"query": "attention", "max_results": 5}, services=services
    )
    assert again.cache_hit is True
    await services.aclose()


async def test_get_paper_uses_paper_cache(sample_feed: str) -> None:
    services = _services(sample_feed)
    a = await get_paper({"arxiv_id": "2401.12345"}, services=services)
    b = await get_paper({"arxiv_id": "2401.12345"}, services=services)
    assert a.title == b.title
    await services.aclose()


async def test_library_add_and_search_offline(sample_feed: str) -> None:
    services = _services(sample_feed)
    await library_add(
        {"arxiv_id": "2401.12345", "tags": ["attention"], "notes": "good intro"},
        services=services,
    )
    listed = await library_list({"tags": ["attention"]}, services=services)
    assert [e.paper.arxiv_id for e in listed] == ["2401.12345"]
    fts = await library_search({"query": "good intro"}, services=services)
    assert fts and fts[0].paper.arxiv_id == "2401.12345"
    await services.aclose()
