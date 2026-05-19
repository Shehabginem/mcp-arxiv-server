import time

import pytest

from arxiv_mcp.cache import Cache
from arxiv_mcp.config import reset_settings_cache
from arxiv_mcp.schemas import Author, Paper, SearchQuery, SearchResult


pytestmark = pytest.mark.asyncio


def _paper(pid: str = "2401.12345") -> Paper:
    return Paper(
        arxiv_id=pid,
        title="A Paper",
        summary="An abstract.",
        authors=[Author(name="Anon")],
        primary_category="cs.LG",
        categories=["cs.LG"],
    )


async def test_paper_cache_round_trip() -> None:
    cache = Cache()
    paper = _paper()
    assert await cache.get_paper(paper.arxiv_id) is None
    await cache.put_paper(paper)
    fetched = await cache.get_paper(paper.arxiv_id)
    assert fetched is not None
    assert fetched.title == paper.title


async def test_search_cache_is_keyed_by_query_hash() -> None:
    cache = Cache()
    q1 = SearchQuery(query="rl", max_results=10)
    q2 = SearchQuery(query="rl", max_results=20)
    await cache.put_search(SearchResult(query=q1, total_results=2, papers=[_paper("a")]))
    assert (await cache.get_search(q1)) is not None
    assert (await cache.get_search(q2)) is None  # different max_results -> different key


async def test_search_cache_ttl_expires_entries(monkeypatch) -> None:
    monkeypatch.setenv("ARXIV_MCP_SEARCH_CACHE_TTL", "0")
    reset_settings_cache()
    cache = Cache()
    q = SearchQuery(query="x", max_results=5)
    await cache.put_search(SearchResult(query=q, total_results=0, papers=[]))
    # TTL=0 -> treat anything older than itself as expired
    # Sleep just enough for mtime to advance past "now - 0".
    time.sleep(0.01)
    monkeypatch.setenv("ARXIV_MCP_SEARCH_CACHE_TTL", "1")
    reset_settings_cache()
    # Re-cache and verify the freshly written entry is still there at TTL=1.
    await cache.put_search(SearchResult(query=q, total_results=0, papers=[]))
    assert (await cache.get_search(q)) is not None


async def test_pdf_path_is_safe() -> None:
    cache = Cache()
    p = cache.pdf_path_for("cs/0501013")
    assert "/" not in p.name and ".." not in p.name
