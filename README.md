# mcp-arxiv-server

A Model Context Protocol server over arXiv. It does what you'd expect
— search, fetch, download, extract — and then adds the parts that
make it actually useful for sustained research: an on-disk cache,
a SQLite library with FTS5 full-text search across saved papers and
your own notes, and a handful of canned MCP prompts wired to the
right tools so the model doesn't have to guess the workflow.

```
$ mcp-arxiv search "sparse attention long context" --category cs.LG -n 5
                10 results for 'sparse attention long context'
┌──────────────┬────────────────────────────────────────────┬─────────────┬───────────────────┐
│ arxiv_id     │ title                                      │ primary_cat │ authors           │
├──────────────┼────────────────────────────────────────────┼─────────────┼───────────────────┤
│ 2401.04658   │ Ring Attention with Block-Wise Transformers│ cs.LG       │ Liu, Zaharia, ... │
│ 2401.01325   │ LongRoPE: Extending LLM Context Window     │ cs.LG       │ Ding, Zhang, ...  │
│ ...          │ ...                                        │ ...         │ ...               │
└──────────────┴────────────────────────────────────────────┴─────────────┴───────────────────┘

$ mcp-arxiv library add 2401.04658 --tag attention --tag long-context --notes "Ring shards KV across devices"
$ mcp-arxiv library search "shard KV across devices"
[ ... matches the saved notes via FTS5 ... ]
```

See [`docs/MCP_SPEC.md`](docs/MCP_SPEC.md) for the full tool / resource / prompt contract.

---

## Architecture

```mermaid
flowchart LR
    Host([Claude Desktop / MCP host]) -- stdio --> S[MCP Server]
    S --> T[Tools]
    S --> R[Resources]
    S --> P[Prompts]

    T --> AC[arXiv API client<br/>httpx + retries]
    T --> CC[on-disk cache<br/>searches + papers + PDFs]
    T --> LIB[(SQLite library<br/>+ FTS5 index)]
    T --> PDF[pypdf extractor]

    AC --> ARX[(arxiv.org)]
    R --> LIB
```

Three subsystems hang off the protocol layer:

- **arXiv I/O.** An async httpx client over the Atom API with retries.
  Search results and per-paper metadata are cached on disk; PDFs are
  cached too so `extract_paper_text` doesn't re-download every time.
- **Local library.** A SQLite database (`papers`, `tags`, `papers_fts`)
  that stores your saved papers, tags, and free-form notes. The FTS5
  virtual table is kept in sync on every write so search finds matches
  in your notes, not just the original abstract.
- **MCP surface.** Ten tools, an `arxiv://<id>` resource scheme, and
  three prompts that pre-wire common workflows (summarize, literature
  review, side-by-side methods comparison).

---

## Quickstart

```bash
git clone https://github.com/Shehabginem/mcp-arxiv-server.git
cd mcp-arxiv-server
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

cp .env.example .env   # defaults work; edit if you want different paths

# Sanity-check the toolkit without an MCP host
mcp-arxiv search "retrieval augmented generation" -n 5
mcp-arxiv library add 2401.12345 --tag rag --notes "skim later"
mcp-arxiv library search "skim"

# Run as a real MCP server (this is what a host invokes)
mcp-arxiv serve
```

### Claude Desktop integration

Add this to your `claude_desktop_config.json` (full example in
[`docs/claude_desktop_config.example.json`](docs/claude_desktop_config.example.json)):

```json
{
  "mcpServers": {
    "arxiv": {
      "command": "mcp-arxiv",
      "args": ["serve"],
      "env": {
        "ARXIV_MCP_CACHE_DIR": "/Users/you/.arxiv-mcp/cache",
        "ARXIV_MCP_LIBRARY_DB": "/Users/you/.arxiv-mcp/library.db"
      }
    }
  }
}
```

Restart Claude Desktop. The server's tools and prompts will show up
in the tool picker; saved papers will appear as resources.

---

## CLI reference

```
mcp-arxiv serve                          run the MCP server on stdio
mcp-arxiv search QUERY [-c CAT] [-a AUTH] [-n N] [--no-cache]
mcp-arxiv library {list,search,add,remove} [arg] [-t TAG] [--notes TEXT]
mcp-arxiv config                         print resolved settings
mcp-arxiv version
```

The non-`serve` commands exercise the same tool functions the MCP
server registers. They're useful for verifying the toolkit and for
ad-hoc CLI usage independent of any MCP host.

---

## Configuration

All settings are environment variables, prefixed with `ARXIV_MCP_`.

| Variable | Default | Purpose |
|----------|---------|---------|
| `ARXIV_MCP_CACHE_DIR` | `./arxiv_cache` | Where searches, paper metadata, and PDFs live. |
| `ARXIV_MCP_LIBRARY_DB` | `./arxiv_library.db` | SQLite database file. |
| `ARXIV_MCP_SEARCH_CACHE_TTL` | `3600` | Seconds before a cached search result is considered stale. |
| `ARXIV_MCP_MAX_RESULTS` | `50` | Hard cap on per-request result count. |
| `ARXIV_MCP_PDF_MAX_CHARS` | `120000` | Truncation point for extracted PDF text. |
| `ARXIV_MCP_REQUEST_TIMEOUT` | `30` | Per-request HTTP timeout. |
| `ARXIV_MCP_USER_AGENT` | `mcp-arxiv-server/0.1` | User-Agent string. |
| `ARXIV_MCP_LOG_LEVEL` | `INFO` | Log level for the package loggers (stderr). |

---

## Design notes

A few decisions worth surfacing:

- **Logging to stderr only.** MCP servers communicate JSON-RPC on stdout,
  so anything we print there corrupts the protocol stream. `logging.py`
  pins the root handler to `sys.stderr`.
- **The library doubles as long-term memory.** Notes go through the
  same FTS5 index as titles and abstracts, so a search for a phrase
  you wrote down three weeks ago returns the paper. The MCP host
  consumes that surface as resources, so the user gets a browseable
  reading list with a real backend behind it.
- **Cache keys are hashes of the full query.** Two searches that differ
  only in `max_results` get different cache entries — that's correct,
  because the cheaper version doesn't have the data the bigger one
  asked for.
- **`find_related` is deterministic.** It picks recent papers by
  overlapping authors in the same primary category. The MCP host can
  re-rank semantically if it wants; this tool just provides a fast,
  reproducible seed list without spending tokens.
- **Tools declare their schemas inline.** Each tool function lives
  next to its JSON Schema in the same module. Adding a new tool means
  writing the schema and the function in one place, then re-exporting
  from `tools/__init__.py` and adding it to the dispatch table — no
  hidden registries.
- **FTS5 with stored columns.** The first cut used `content=''`
  (contentless FTS5) but that made `SELECT arxiv_id FROM papers_fts`
  return `NULL` because the column wasn't actually stored. The schema
  now stores the indexed columns; commit history preserves the fix.

---

## Security and caveats

- **No API auth.** arXiv's API is anonymous; there's nothing to leak.
  Be a polite citizen: don't set `ARXIV_MCP_REQUEST_TIMEOUT` to one
  second and hammer the API with a tight loop.
- **PDF extraction is best-effort.** pypdf occasionally chokes on a
  single page of a paper. Per-page failures are logged and skipped —
  you get the rest of the text rather than nothing.
- **The library is yours.** Notes are stored in plain SQLite on
  disk. If the file moves, point `ARXIV_MCP_LIBRARY_DB` at the new
  location.

---

## Project layout

```
arxiv_mcp/
├── cli.py                  # Typer commands
├── config.py               # Pydantic-Settings
├── logging.py              # stderr-only logger
├── schemas.py              # Paper, SearchQuery, SearchResult, LibraryEntry
├── arxiv_client.py         # httpx + Atom parser
├── cache.py                # on-disk cache (searches / papers / PDFs)
├── library.py              # SQLite + FTS5
├── pdf.py                  # pypdf extraction
├── services.py             # process-wide container
├── tools/
│   ├── search.py           # search_papers / get_paper / find_related
│   ├── pdf_tools.py        # download_pdf / extract_paper_text
│   └── library_tools.py    # library_add / list / search / update_notes / remove
└── server/
    ├── app.py              # build_server: registers tools/resources/prompts
    ├── resources.py        # arxiv:// URI scheme
    ├── prompts.py          # canned research workflows
    └── runtime.py          # stdio transport

docs/
├── MCP_SPEC.md             # full tool / resource / prompt contract
└── claude_desktop_config.example.json
```

---

## Development

```bash
pip install -e ".[dev]"
pytest          # 22 tests, ~0.5s, no network
ruff check .
mypy arxiv_mcp
```

The test suite covers the Atom parser against a fixture feed, the
client over `httpx.MockTransport`, the cache with TTL enforcement,
the library with FTS5 hits in notes (the regression test for the
content='' bug lives here), and `build_server` registering every
expected handler / tool / prompt.

---

## Roadmap

- **A `--http` transport** for hosts other than Claude Desktop.
- **Citation graph** via OpenAlex when the paper has a DOI.
- **Incremental PDF caching** that downloads only the pages
  `extract_paper_text` actually needs.
- **Export** the library to BibTeX / RIS.

---

## License

MIT. See [LICENSE](./LICENSE).
