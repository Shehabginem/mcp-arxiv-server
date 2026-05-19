# MCP Specification: mcp-arxiv-server

This document is the authoritative contract for every tool, resource,
and prompt the server exposes. It's checked in alongside the code so
host integrators can read it without booting the server.

Server name: **`mcp-arxiv-server`**
Transport: **stdio** (the Claude Desktop default).
Protocol: MCP, as implemented by the [`mcp`](https://pypi.org/project/mcp/) Python SDK.

---

## Tools

All tool input schemas are JSON Schema draft 2020-12. The `arxiv_id`
parameter throughout accepts the bare id (e.g. `2401.12345`), the
versioned form (`2401.12345v3`), or the abs URL — all three normalize
to the bare canonical id.

### `search_papers`
Search arXiv. Cached on disk; pass `no_cache=true` to bypass.

| field | type | required | default | notes |
|-------|------|----------|---------|-------|
| `query` | string | yes | — | Free-text query (matches title, abstract, authors). |
| `categories` | string[] | no | `[]` | arXiv category codes (`cs.LG`, `stat.ML`, ...). ANDed with the query. |
| `authors` | string[] | no | `[]` | Author names, ANDed with the query. |
| `published_after` | string (date) | no | — | YYYY-MM-DD. |
| `published_before` | string (date) | no | — | YYYY-MM-DD. |
| `max_results` | integer | no | `10` | 1–100. |
| `sort_by` | enum | no | `relevance` | `relevance` / `lastUpdatedDate` / `submittedDate`. |
| `sort_order` | enum | no | `descending` | `ascending` / `descending`. |
| `no_cache` | boolean | no | `false` | Bypass the on-disk search cache. |

Result: a `SearchResult` JSON object containing the original query, `total_results`, `papers[]`, and a `cache_hit` flag.

### `get_paper`
Fetch a single paper's metadata.

| field | type | required |
|-------|------|----------|
| `arxiv_id` | string | yes |

Result: a `Paper` JSON object.

### `find_related`
Deterministic baseline of related papers: takes the seed's authors (top 3) and primary category, returns recent papers by those authors in that category. Falls back to a category+title search if the seed has no authors.

| field | type | required | default |
|-------|------|----------|---------|
| `arxiv_id` | string | yes | — |
| `max_results` | integer | no | `5` |

Result: a `SearchResult` JSON object.

### `download_pdf`
Download a paper's PDF to the local cache.

| field | type | required | default |
|-------|------|----------|---------|
| `arxiv_id` | string | yes | — |
| `force` | boolean | no | `false` |

Result: `{arxiv_id, path, cached, bytes}`. `cached=true` means the file was already on disk and not re-downloaded.

### `extract_paper_text`
Extract text from a cached PDF. Auto-downloads by default.

| field | type | required | default |
|-------|------|----------|---------|
| `arxiv_id` | string | yes | — |
| `page_start` | integer | no | `1` |
| `page_end` | integer | no | last page |
| `max_chars` | integer | no | `60000` |
| `auto_download` | boolean | no | `true` |

Result: `{arxiv_id, page_count, char_count, text}`.

### `library_add`
Save a paper to the local SQLite library with tags and notes. Upsert: calling again replaces tags and notes for the same `arxiv_id`.

| field | type | required | default |
|-------|------|----------|---------|
| `arxiv_id` | string | yes | — |
| `tags` | string[] | no | `[]` |
| `notes` | string | no | `""` |

Result: a `LibraryEntry` JSON object.

### `library_list`
List saved papers, optionally filtered by tags (AND semantics across multiple tags).

| field | type | required | default |
|-------|------|----------|---------|
| `tags` | string[] | no | `[]` |
| `limit` | integer | no | `50` |
| `offset` | integer | no | `0` |

Result: `LibraryEntry[]`.

### `library_search`
Full-text search (SQLite FTS5) over saved `(title, abstract, notes)`.

| field | type | required | default |
|-------|------|----------|---------|
| `query` | string | yes | — |
| `limit` | integer | no | `20` |

Result: `LibraryEntry[]`, ordered by FTS5 rank.

### `library_update_notes`
Replace the notes for a saved paper. The FTS5 index is updated atomically.

| field | type | required |
|-------|------|----------|
| `arxiv_id` | string | yes |
| `notes` | string | yes |

Result: `{updated: bool}`.

### `library_remove`
Remove a paper (cascades to tags and FTS rows).

| field | type | required |
|-------|------|----------|
| `arxiv_id` | string | yes |

Result: `{removed: bool}`.

---

## Resources

URI scheme: **`arxiv://<arxiv_id>`**.

`list_resources` enumerates every paper currently saved in the local
library. `read_resource(arxiv://<id>)` returns a Markdown document with:

- Metadata (title, authors, categories, dates, abs/pdf URLs).
- The full abstract.
- User-supplied tags and notes.
- The first ~4000 characters of extracted PDF text, if the PDF is cached.

`mimeType` is `text/markdown`.

---

## Prompts

Each prompt is a templated set of seed messages the host can splat into a fresh conversation.

### `summarize_paper`
| argument | required |
|----------|----------|
| `arxiv_id` | yes |
| `audience` | no |

### `literature_review`
| argument | required |
|----------|----------|
| `topic` | yes |
| `max_papers` | no |

### `compare_methods`
| argument | required |
|----------|----------|
| `arxiv_id_a` | yes |
| `arxiv_id_b` | yes |

The rendered prompts explicitly reference which tools to call (e.g. "use `get_paper`, then `extract_paper_text` with page_end=4"), nudging the model toward the right workflow rather than relying on it to guess.

---

## Errors

Every tool returns text content; on failure the text is a JSON object with an `error` field plus a human-readable `message`. The server never crashes the protocol stream on a tool error — the host sees the structured failure and can decide whether to retry or surface it to the user.
