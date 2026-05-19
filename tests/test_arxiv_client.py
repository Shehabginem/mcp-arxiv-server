import httpx
import pytest

from arxiv_mcp.arxiv_client import ArxivClient, _normalize_id, _quote, _parse_feed
from arxiv_mcp.schemas import SearchQuery




@pytest.mark.asyncio
async def test_parse_feed_yields_papers(sample_feed) -> None:
    total, papers = _parse_feed(sample_feed)
    assert total == 2
    assert len(papers) == 2
    p = papers[0]
    assert p.arxiv_id == "2401.12345"
    assert p.version == 2
    assert p.title == "Attention Is All You Need, Probably"
    assert {a.name for a in p.authors} == {"Alice Engineer", "Bob Researcher"}
    assert p.primary_category == "cs.LG"
    assert "stat.ML" in p.categories
    assert p.pdf_url and p.pdf_url.endswith(".pdf")
    assert p.doi == "10.1234/example"


@pytest.mark.asyncio
async def test_search_round_trip(sample_feed) -> None:
    transport = httpx.MockTransport(lambda req: httpx.Response(200, text=sample_feed))
    client = httpx.AsyncClient(transport=transport)
    arx = ArxivClient(client=client)
    total, papers = await arx.search(SearchQuery(query="attention", max_results=5))
    assert total == 2
    assert papers[0].arxiv_id == "2401.12345"
    await arx.aclose()
    await client.aclose()


@pytest.mark.asyncio
async def test_get_by_id_returns_first_paper(sample_feed) -> None:
    transport = httpx.MockTransport(lambda req: httpx.Response(200, text=sample_feed))
    client = httpx.AsyncClient(transport=transport)
    arx = ArxivClient(client=client)
    paper = await arx.get_by_id("2401.12345")
    assert paper is not None
    assert paper.title.startswith("Attention")
    await arx.aclose()
    await client.aclose()


def test_normalize_id_strips_version_and_url() -> None:
    assert _normalize_id("https://arxiv.org/abs/2401.12345v3") == "2401.12345"
    assert _normalize_id("2401.12345") == "2401.12345"
    assert _normalize_id("cs/0501013") == "cs/0501013"


def test_quote_wraps_multiword_terms() -> None:
    assert _quote("transformer") == "transformer"
    assert _quote("attention mechanism") == '"attention mechanism"'
    assert _quote('"already quoted"') == '"already quoted"'
