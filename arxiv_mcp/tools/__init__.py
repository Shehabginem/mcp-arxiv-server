"""All MCP tools exposed by the server."""
from __future__ import annotations

from .library_tools import (
    LIBRARY_ADD_SCHEMA,
    LIBRARY_LIST_SCHEMA,
    LIBRARY_REMOVE_SCHEMA,
    LIBRARY_SEARCH_SCHEMA,
    LIBRARY_UPDATE_NOTES_SCHEMA,
    library_add,
    library_list,
    library_remove,
    library_search,
    library_update_notes,
)
from .pdf_tools import (
    DOWNLOAD_PDF_SCHEMA,
    EXTRACT_TEXT_SCHEMA,
    download_pdf,
    extract_paper_text,
)
from .search import (
    FIND_RELATED_SCHEMA,
    GET_PAPER_SCHEMA,
    SEARCH_PAPERS_SCHEMA,
    find_related,
    get_paper,
    search_papers,
)


__all__ = [
    "search_papers", "SEARCH_PAPERS_SCHEMA",
    "get_paper", "GET_PAPER_SCHEMA",
    "find_related", "FIND_RELATED_SCHEMA",
    "download_pdf", "DOWNLOAD_PDF_SCHEMA",
    "extract_paper_text", "EXTRACT_TEXT_SCHEMA",
    "library_add", "LIBRARY_ADD_SCHEMA",
    "library_list", "LIBRARY_LIST_SCHEMA",
    "library_search", "LIBRARY_SEARCH_SCHEMA",
    "library_remove", "LIBRARY_REMOVE_SCHEMA",
    "library_update_notes", "LIBRARY_UPDATE_NOTES_SCHEMA",
]
