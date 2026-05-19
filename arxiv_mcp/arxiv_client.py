"""Async client for the arXiv Atom API.

The arXiv API returns Atom 1.0 XML. We parse it with the standard
library's ElementTree — no extra dep, the schema is stable, and the
parser is forgiving enough for the messy author/affiliation cases.

Query construction follows the documented arXiv search syntax:
https://info.arxiv.org/help/api/user-manual.html#query_details
"""
from __future__ import annotations

import asyncio
import re
from datetime import datetime
from typing import Any
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

import httpx
from tenacity import (
    AsyncRetrying,
    RetryError,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from .config import get_settings
from .logging import get_logger
from .schemas import Author, Paper, SearchQuery


log = get_logger(__name__)


ARXIV_API_URL = "https://export.arxiv.org/api/query"

_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "opensearch": "http://a9.com/-/spec/opensearch/1.1/",
    "arxiv": "http://arxiv.org/schemas/atom",
}


class ArxivError(RuntimeError):
    """Raised on a non-retryable arXiv failure."""


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return 500 <= exc.response.status_code < 600
    if isinstance(exc, (httpx.RequestError, asyncio.TimeoutError, ConnectionError)):
        return True
    return False


class ArxivClient:
    """Thin async wrapper over the arXiv Atom API."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        settings = get_settings()
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            headers={"User-Agent": settings.user_agent},
            timeout=settings.request_timeout,
            follow_redirects=True,
        )

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def search(self, query: SearchQuery) -> tuple[int, list[Paper]]:
        params = _build_params(query)
        xml = await self._get(ARXIV_API_URL, params=params)
        total, papers = _parse_feed(xml)
        return total, papers

    async def get_by_id(self, arxiv_id: str) -> Paper | None:
        params = {"id_list": _normalize_id(arxiv_id), "max_results": 1}
        xml = await self._get(ARXIV_API_URL, params=params)
        _, papers = _parse_feed(xml)
        return papers[0] if papers else None

    async def download_pdf(self, paper: Paper, *, dest_path) -> None:
        if not paper.pdf_url:
            raise ArxivError(f"paper {paper.arxiv_id!r} has no pdf_url")
        async with self._client.stream("GET", paper.pdf_url) as resp:
            resp.raise_for_status()
            with open(dest_path, "wb") as f:
                async for chunk in resp.aiter_bytes(chunk_size=64 * 1024):
                    f.write(chunk)

    async def _get(self, url: str, *, params: dict[str, Any]) -> str:
        try:
            async for attempt in AsyncRetrying(
                retry=retry_if_exception(_is_retryable),
                wait=wait_exponential(multiplier=1, min=1, max=15),
                stop=stop_after_attempt(4),
                reraise=True,
            ):
                with attempt:
                    resp = await self._client.get(url, params=params)
                    resp.raise_for_status()
                    return resp.text
            return ""  # pragma: no cover - unreachable
        except RetryError as exc:  # pragma: no cover
            raise exc.last_attempt.exception() from exc
        except httpx.HTTPStatusError as exc:
            raise ArxivError(f"arXiv responded {exc.response.status_code}") from exc


def _build_params(q: SearchQuery) -> dict[str, Any]:
    """Compose the arXiv search_query expression from a SearchQuery."""
    terms: list[str] = []
    if q.query:
        terms.append(f"all:{_quote(q.query)}")
    for cat in q.categories:
        terms.append(f"cat:{cat}")
    for author in q.authors:
        terms.append(f"au:{_quote(author)}")
    if q.published_after:
        terms.append(
            f"submittedDate:[{q.published_after.strftime('%Y%m%d%H%M')} TO "
            f"{(q.published_before or datetime.utcnow()).strftime('%Y%m%d%H%M')}]"
        )

    search_expr = " AND ".join(t for t in terms if t) or "all:*"
    return {
        "search_query": search_expr,
        "start": q.start,
        "max_results": min(q.max_results, get_settings().max_results),
        "sortBy": q.sort_by,
        "sortOrder": q.sort_order,
    }


def _quote(s: str) -> str:
    s = s.strip()
    if not s:
        return s
    # If the user already quoted, leave it alone.
    if s.startswith('"') and s.endswith('"'):
        return s
    if any(ch in s for ch in " \t"):
        return f'"{s}"'
    return s


_ID_RE = re.compile(r"^(?:https?://arxiv\.org/abs/)?(?P<id>[A-Za-z0-9.\-/]+?)(?:v\d+)?$")


def _normalize_id(arxiv_id: str) -> str:
    m = _ID_RE.match(arxiv_id.strip())
    if not m:
        return arxiv_id.strip()
    return m.group("id")


def _parse_feed(xml: str) -> tuple[int, list[Paper]]:
    root = ET.fromstring(xml)
    total = int(root.findtext("opensearch:totalResults", default="0", namespaces=_NS) or 0)
    papers = [
        _parse_entry(entry)
        for entry in root.findall("atom:entry", _NS)
    ]
    return total, [p for p in papers if p is not None]


def _parse_entry(entry: ET.Element) -> Paper | None:
    arxiv_id_url = (entry.findtext("atom:id", default="", namespaces=_NS) or "").strip()
    arxiv_id, version = _split_id_version(arxiv_id_url)
    if not arxiv_id:
        return None

    title = _clean_whitespace(entry.findtext("atom:title", default="", namespaces=_NS) or "")
    summary = _clean_whitespace(entry.findtext("atom:summary", default="", namespaces=_NS) or "")
    published = _parse_dt(entry.findtext("atom:published", default="", namespaces=_NS))
    updated = _parse_dt(entry.findtext("atom:updated", default="", namespaces=_NS))

    authors: list[Author] = []
    for a in entry.findall("atom:author", _NS):
        name = (a.findtext("atom:name", default="", namespaces=_NS) or "").strip()
        if not name:
            continue
        aff = a.findtext("arxiv:affiliation", default="", namespaces=_NS) or None
        authors.append(Author(name=name, affiliation=aff or None))

    primary = entry.find("arxiv:primary_category", _NS)
    primary_category = primary.get("term") if primary is not None else None
    categories = [c.get("term", "") for c in entry.findall("atom:category", _NS) if c.get("term")]

    pdf_url = None
    abs_url = None
    for link in entry.findall("atom:link", _NS):
        rel = link.get("rel")
        title_attr = link.get("title")
        href = link.get("href")
        if not href:
            continue
        if title_attr == "pdf" or href.endswith(".pdf"):
            pdf_url = href
        elif rel == "alternate":
            abs_url = href

    doi = entry.findtext("arxiv:doi", default=None, namespaces=_NS)
    comment = entry.findtext("arxiv:comment", default=None, namespaces=_NS)

    return Paper(
        arxiv_id=arxiv_id,
        version=version,
        title=title,
        summary=summary,
        authors=authors,
        primary_category=primary_category,
        categories=categories,
        published=published,
        updated=updated,
        pdf_url=pdf_url,
        abs_url=abs_url,
        doi=doi,
        comment=_clean_whitespace(comment) if comment else None,
    )


def _split_id_version(url: str) -> tuple[str, int | None]:
    if not url:
        return "", None
    base = url.split("/abs/")[-1]
    m = re.match(r"(?P<id>.+?)(?:v(?P<v>\d+))?$", base)
    if not m:
        return base, None
    return m.group("id"), int(m.group("v")) if m.group("v") else None


def _parse_dt(s: str) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def _clean_whitespace(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()
