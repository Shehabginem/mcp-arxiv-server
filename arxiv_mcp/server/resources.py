"""MCP resources backed by the local library.

Each saved paper is exposed as an ``arxiv://<arxiv_id>`` resource.
Reading the resource returns a formatted human-readable view that
combines the metadata, the user's tags and notes, and (if cached)
the first chunk of the extracted text.
"""
from __future__ import annotations

from textwrap import shorten
from urllib.parse import quote, unquote

from ..pdf import extract_text
from ..schemas import LibraryEntry
from ..services import Services


URI_SCHEME = "arxiv://"


def uri_for(arxiv_id: str) -> str:
    return f"{URI_SCHEME}{quote(arxiv_id, safe='./')}"


def parse_uri(uri: str) -> str | None:
    if not uri.startswith(URI_SCHEME):
        return None
    return unquote(uri[len(URI_SCHEME):])


async def render_resource(entry: LibraryEntry, *, services: Services) -> str:
    paper = entry.paper
    authors = ", ".join(a.name for a in paper.authors[:8])
    if len(paper.authors) > 8:
        authors += f", ... (+{len(paper.authors) - 8} more)"

    lines = [
        f"# {paper.title}",
        "",
        f"**arxiv_id**: {paper.arxiv_id}",
        f"**authors**: {authors}",
        f"**primary_category**: {paper.primary_category or '-'}",
        f"**categories**: {', '.join(paper.categories) or '-'}",
        f"**published**: {paper.published.isoformat() if paper.published else '-'}",
        f"**updated**: {paper.updated.isoformat() if paper.updated else '-'}",
        f"**abs_url**: {paper.abs_url or '-'}",
        f"**pdf_url**: {paper.pdf_url or '-'}",
        "",
        "## Abstract",
        "",
        paper.summary or "(no abstract available)",
    ]

    if entry.tags:
        lines += ["", "## Tags", "", ", ".join(entry.tags)]
    if entry.notes:
        lines += ["", "## Notes", "", entry.notes]

    if services.cache.has_pdf(paper.arxiv_id):
        text = await extract_text(
            services.cache.pdf_path_for(paper.arxiv_id),
            page_start=1,
            page_end=3,
            max_chars=4000,
        )
        if text:
            lines += [
                "",
                "## First pages (truncated)",
                "",
                shorten(text, width=4000, placeholder=" ..."),
            ]

    return "\n".join(lines)
