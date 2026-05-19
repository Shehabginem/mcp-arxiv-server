"""Typer CLI: serve, search, library, version.

Most commands except ``serve`` exercise the same tool functions the
MCP server registers, so a developer can sanity-check the toolkit
without an MCP host.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from . import __version__
from .config import get_settings, reset_settings_cache
from .logging import configure_logging
from .server.runtime import run_stdio
from .services import Services
from .tools import library_add, library_list, library_remove, library_search, search_papers


app = typer.Typer(
    help="MCP server over arXiv: search, fetch, extract, library.",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()


@app.callback()
def _root(
    verbose: Annotated[bool, typer.Option("--verbose", "-v", help="DEBUG logging.")] = False,
) -> None:
    if verbose:
        import os

        os.environ["ARXIV_MCP_LOG_LEVEL"] = "DEBUG"
        reset_settings_cache()
    configure_logging()


@app.command()
def version() -> None:
    """Print the package version."""
    typer.echo(__version__)


@app.command()
def serve() -> None:
    """Run the MCP server on stdio (for Claude Desktop and other MCP hosts)."""
    asyncio.run(run_stdio())


@app.command()
def search(
    query: Annotated[str, typer.Argument(help="Free-text query.")],
    category: Annotated[list[str], typer.Option("--category", "-c", help="arXiv category code.")] = [],
    author: Annotated[list[str], typer.Option("--author", "-a", help="Author name.")] = [],
    max_results: Annotated[int, typer.Option("--max", "-n")] = 10,
    no_cache: Annotated[bool, typer.Option("--no-cache")] = False,
) -> None:
    """Run a search and print results as a table."""

    async def _run():
        async with _services_ctx() as services:
            return await search_papers(
                {
                    "query": query,
                    "categories": category,
                    "authors": author,
                    "max_results": max_results,
                    "no_cache": no_cache,
                },
                services=services,
            )

    result = asyncio.run(_run())
    _print_results(result)


@app.command(name="library")
def library_cmd(
    action: Annotated[str, typer.Argument(help="One of: list, search, add, remove.")],
    arg: Annotated[str | None, typer.Argument(help="arxiv_id or search query")] = None,
    tags: Annotated[list[str], typer.Option("--tag", "-t")] = [],
    notes: Annotated[str, typer.Option("--notes")] = "",
) -> None:
    """Inspect or mutate the local library."""

    async def _run():
        async with _services_ctx() as services:
            if action == "list":
                return await library_list({"tags": tags}, services=services)
            if action == "search":
                if not arg:
                    raise typer.BadParameter("library search requires a query argument")
                return await library_search({"query": arg}, services=services)
            if action == "add":
                if not arg:
                    raise typer.BadParameter("library add requires an arxiv_id")
                return await library_add(
                    {"arxiv_id": arg, "tags": tags, "notes": notes}, services=services
                )
            if action == "remove":
                if not arg:
                    raise typer.BadParameter("library remove requires an arxiv_id")
                return await library_remove({"arxiv_id": arg}, services=services)
            raise typer.BadParameter(f"unknown action: {action!r}")

    out = asyncio.run(_run())
    typer.echo(_render(out))


@app.command(name="config")
def show_config() -> None:
    """Print the resolved configuration."""
    s = get_settings()
    payload = {
        "cache_dir": str(s.cache_dir),
        "library_db": str(s.library_db),
        "search_cache_ttl": s.search_cache_ttl,
        "max_results": s.max_results,
        "pdf_max_chars": s.pdf_max_chars,
        "user_agent": s.user_agent,
    }
    typer.echo(json.dumps(payload, indent=2))


class _services_ctx:
    def __init__(self) -> None:
        self._services: Services | None = None

    async def __aenter__(self) -> Services:
        self._services = Services()
        return self._services

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self._services is not None:
            await self._services.aclose()


def _print_results(result) -> None:
    table = Table(
        title=f"{result.total_results} results for {result.query.query!r}"
        + (" [cache]" if result.cache_hit else ""),
        show_header=True,
        header_style="bold",
    )
    table.add_column("arxiv_id", style="cyan")
    table.add_column("title")
    table.add_column("primary_cat")
    table.add_column("authors")
    for p in result.papers:
        table.add_row(
            p.arxiv_id,
            (p.title[:80] + "…") if len(p.title) > 80 else p.title,
            p.primary_category or "-",
            ", ".join(a.name for a in p.authors[:3])
            + (", …" if len(p.authors) > 3 else ""),
        )
    console.print(table)


def _render(value) -> str:
    if hasattr(value, "model_dump_json"):
        return value.model_dump_json(indent=2)
    if isinstance(value, list):
        return json.dumps(
            [v.model_dump(mode="json") if hasattr(v, "model_dump") else v for v in value],
            indent=2,
            default=str,
        )
    return json.dumps(value, indent=2, default=str)


def main() -> None:  # pragma: no cover
    app()


if __name__ == "__main__":  # pragma: no cover
    main()
