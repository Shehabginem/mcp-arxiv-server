"""Wire the server to a transport and run it until the host closes the stream."""
from __future__ import annotations

import asyncio

from mcp.server.stdio import stdio_server

from ..logging import configure_logging, get_logger
from .app import build_server


log = get_logger(__name__)


async def run_stdio() -> None:
    """Run the MCP server over stdio (the Claude Desktop default)."""
    configure_logging()
    server, services = build_server()
    log.info("mcp-arxiv-server starting on stdio")
    try:
        async with stdio_server() as (read_stream, write_stream):
            await server.run(
                read_stream,
                write_stream,
                server.create_initialization_options(),
            )
    finally:
        await services.aclose()


def main() -> None:  # pragma: no cover - process entry point
    asyncio.run(run_stdio())


if __name__ == "__main__":  # pragma: no cover
    main()
