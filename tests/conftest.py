"""Shared fixtures and a sample Atom feed fixture."""
from __future__ import annotations

from pathlib import Path

import pytest

from arxiv_mcp.config import reset_settings_cache


@pytest.fixture(autouse=True)
def _env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARXIV_MCP_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("ARXIV_MCP_LIBRARY_DB", str(tmp_path / "library.db"))
    monkeypatch.setenv("ARXIV_MCP_SEARCH_CACHE_TTL", "60")
    reset_settings_cache()
    yield
    reset_settings_cache()


SAMPLE_FEED = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/"
      xmlns:arxiv="http://arxiv.org/schemas/atom">
  <opensearch:totalResults>2</opensearch:totalResults>
  <entry>
    <id>http://arxiv.org/abs/2401.12345v2</id>
    <title>Attention Is All You Need, Probably</title>
    <summary>We propose a transformer variant that scales like the original.</summary>
    <published>2024-01-15T10:00:00Z</published>
    <updated>2024-01-20T12:00:00Z</updated>
    <author><name>Alice Engineer</name></author>
    <author><name>Bob Researcher</name><arxiv:affiliation>Acme U</arxiv:affiliation></author>
    <arxiv:primary_category term="cs.LG"/>
    <category term="cs.LG"/>
    <category term="stat.ML"/>
    <link rel="alternate" type="text/html" href="http://arxiv.org/abs/2401.12345v2"/>
    <link title="pdf" rel="related" type="application/pdf" href="http://arxiv.org/pdf/2401.12345v2.pdf"/>
    <arxiv:doi>10.1234/example</arxiv:doi>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/2402.00007</id>
    <title>Sparse Attention for Long Contexts</title>
    <summary>A new sparse attention scheme reduces compute by 4x.</summary>
    <published>2024-02-01T00:00:00Z</published>
    <updated>2024-02-01T00:00:00Z</updated>
    <author><name>Carol Hacker</name></author>
    <arxiv:primary_category term="cs.LG"/>
    <category term="cs.LG"/>
    <link rel="alternate" href="http://arxiv.org/abs/2402.00007"/>
    <link title="pdf" rel="related" type="application/pdf" href="http://arxiv.org/pdf/2402.00007.pdf"/>
  </entry>
</feed>
"""


@pytest.fixture
def sample_feed() -> str:
    return SAMPLE_FEED
