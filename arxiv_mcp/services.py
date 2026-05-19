"""Shared service container: arxiv client, cache, library.

Tools and the MCP server hold a reference to the same ``Services``
instance so caching is process-wide and the library is opened once.
"""
from __future__ import annotations

from .arxiv_client import ArxivClient
from .cache import Cache
from .library import Library


class Services:
    def __init__(
        self,
        *,
        client: ArxivClient | None = None,
        cache: Cache | None = None,
        library: Library | None = None,
    ) -> None:
        self.client = client or ArxivClient()
        self.cache = cache or Cache()
        self.library = library or Library()

    async def aclose(self) -> None:
        await self.client.aclose()
