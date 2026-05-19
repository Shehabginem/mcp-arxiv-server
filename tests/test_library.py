import pytest

from arxiv_mcp.library import Library
from arxiv_mcp.schemas import Author, Paper


pytestmark = pytest.mark.asyncio


def _paper(pid: str, title: str, summary: str = "") -> Paper:
    return Paper(
        arxiv_id=pid,
        title=title,
        summary=summary,
        authors=[Author(name="A")],
        primary_category="cs.LG",
    )


async def test_add_and_get_round_trip() -> None:
    lib = Library()
    p = _paper("2401.00001", "Foo paper")
    entry = await lib.add(p, tags=["llm", "agents"], notes="great paper")
    assert entry.tags == ["llm", "agents"]
    fetched = await lib.get("2401.00001")
    assert fetched is not None
    assert fetched.notes == "great paper"
    assert sorted(fetched.tags) == ["agents", "llm"]


async def test_add_is_idempotent_and_replaces_tags() -> None:
    lib = Library()
    p = _paper("x.1", "title")
    await lib.add(p, tags=["a", "b"])
    await lib.add(p, tags=["c"])
    entry = await lib.get("x.1")
    assert entry is not None
    assert entry.tags == ["c"]


async def test_list_filters_by_all_tags() -> None:
    lib = Library()
    await lib.add(_paper("p1", "p1"), tags=["llm"])
    await lib.add(_paper("p2", "p2"), tags=["llm", "agents"])
    await lib.add(_paper("p3", "p3"), tags=["agents"])
    only_llm_and_agents = await lib.list_entries(tags=["llm", "agents"])
    ids = {e.paper.arxiv_id for e in only_llm_and_agents}
    assert ids == {"p2"}


async def test_full_text_search_finds_terms_in_notes() -> None:
    lib = Library()
    await lib.add(
        _paper("p1", "Sparse attention paper", "sparse attention discussion"),
        notes="my notes mention monosemanticity",
    )
    hits = await lib.search("monosemanticity")
    assert len(hits) == 1
    assert hits[0].paper.arxiv_id == "p1"


async def test_update_notes_refreshes_fts() -> None:
    lib = Library()
    await lib.add(_paper("p1", "Title", "abstract"), notes="initial")
    assert (await lib.search("initial"))[0].paper.arxiv_id == "p1"
    assert await lib.update_notes("p1", "revised observation")
    assert await lib.search("initial") == []
    hits = await lib.search("revised")
    assert hits[0].paper.arxiv_id == "p1"


async def test_remove_clears_tags_and_fts() -> None:
    lib = Library()
    await lib.add(_paper("p1", "Title"), tags=["x"])
    assert await lib.remove("p1") is True
    assert await lib.get("p1") is None
    assert await lib.search("Title") == []
