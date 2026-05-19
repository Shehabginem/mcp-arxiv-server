"""MCP tools for PDF download and text extraction."""
from __future__ import annotations

from typing import Any

from ..logging import get_logger
from ..pdf import count_pages, extract_text
from ..services import Services
from .search import get_paper


log = get_logger(__name__)


DOWNLOAD_PDF_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "arxiv_id": {"type": "string"},
        "force": {
            "type": "boolean",
            "default": False,
            "description": "Re-download even if the PDF is already cached.",
        },
    },
    "required": ["arxiv_id"],
}


EXTRACT_TEXT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "arxiv_id": {"type": "string"},
        "page_start": {"type": "integer", "minimum": 1, "default": 1},
        "page_end": {"type": "integer", "minimum": 1},
        "max_chars": {"type": "integer", "minimum": 200, "default": 60000},
        "auto_download": {
            "type": "boolean",
            "default": True,
            "description": "Download the PDF if it isn't cached yet.",
        },
    },
    "required": ["arxiv_id"],
}


async def download_pdf(args: dict[str, Any], *, services: Services) -> dict[str, Any]:
    arxiv_id = args["arxiv_id"].strip()
    force = bool(args.get("force", False))

    target = services.cache.pdf_path_for(arxiv_id)
    if target.exists() and not force:
        return {
            "arxiv_id": arxiv_id,
            "path": str(target),
            "cached": True,
            "bytes": target.stat().st_size,
        }

    paper = await get_paper({"arxiv_id": arxiv_id}, services=services)
    await services.client.download_pdf(paper, dest_path=target)
    if services.library:
        # Best-effort: if the paper is already in the library, flip the flag.
        try:
            await services.library.mark_pdf_cached(arxiv_id, True)
        except Exception as exc:  # noqa: BLE001
            log.debug("library mark_pdf_cached skipped: %s", exc)

    return {
        "arxiv_id": arxiv_id,
        "path": str(target),
        "cached": False,
        "bytes": target.stat().st_size,
    }


async def extract_paper_text(args: dict[str, Any], *, services: Services) -> dict[str, Any]:
    arxiv_id = args["arxiv_id"].strip()
    auto = bool(args.get("auto_download", True))

    pdf_path = services.cache.pdf_path_for(arxiv_id)
    if not pdf_path.exists():
        if not auto:
            raise FileNotFoundError(
                f"pdf for {arxiv_id!r} not cached; call download_pdf first or pass auto_download=true"
            )
        await download_pdf({"arxiv_id": arxiv_id}, services=services)

    text = await extract_text(
        pdf_path,
        page_start=int(args.get("page_start", 1)),
        page_end=int(args["page_end"]) if "page_end" in args else None,
        max_chars=int(args.get("max_chars", 60_000)),
    )
    page_count = await count_pages(pdf_path)
    return {
        "arxiv_id": arxiv_id,
        "page_count": page_count,
        "char_count": len(text),
        "text": text,
    }
