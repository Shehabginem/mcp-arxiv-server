"""MCP prompts: pre-baked research workflows.

Each prompt is a templated set of messages the host can splat into
its conversation with the user. The arguments declared in
``PROMPT_DEFINITIONS`` are presented to the user as required fields
when they pick the prompt.
"""
from __future__ import annotations

from typing import Any


PROMPT_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "summarize_paper",
        "description": "Produce a concise structured summary of one arXiv paper, with citation hooks.",
        "arguments": [
            {"name": "arxiv_id", "description": "arXiv id of the paper to summarize.", "required": True},
            {"name": "audience", "description": "Target audience (e.g. 'engineering manager').", "required": False},
        ],
    },
    {
        "name": "literature_review",
        "description": "Plan and draft a literature review on a topic using the local library.",
        "arguments": [
            {"name": "topic", "description": "Topic of the review.", "required": True},
            {"name": "max_papers", "description": "How many papers to anchor the review on.", "required": False},
        ],
    },
    {
        "name": "compare_methods",
        "description": "Compare the methods of two arXiv papers in a structured table.",
        "arguments": [
            {"name": "arxiv_id_a", "description": "First paper.", "required": True},
            {"name": "arxiv_id_b", "description": "Second paper.", "required": True},
        ],
    },
]


def render_prompt(name: str, args: dict[str, str]) -> list[dict[str, Any]]:
    """Return the message list for the given prompt + arguments."""
    if name == "summarize_paper":
        return _summarize(args)
    if name == "literature_review":
        return _literature_review(args)
    if name == "compare_methods":
        return _compare(args)
    raise ValueError(f"unknown prompt: {name!r}")


def _summarize(args: dict[str, str]) -> list[dict[str, Any]]:
    arxiv_id = args.get("arxiv_id", "").strip()
    audience = args.get("audience", "").strip() or "a researcher in the same subfield"
    user_text = (
        f"Summarize arXiv paper {arxiv_id!r} for {audience}.\n\n"
        "Use the `get_paper` tool to fetch the metadata and abstract, "
        "then if useful call `extract_paper_text` with page_end=4 to skim "
        "the introduction. Produce:\n\n"
        "1. One-paragraph TL;DR.\n"
        "2. The problem the paper addresses (concrete, not vague).\n"
        "3. The method, including the single most important design choice.\n"
        "4. The headline result(s) with numbers if reported.\n"
        "5. Limitations the authors themselves flag.\n"
        "6. Why a reader in this subfield should or should not read the full paper.\n\n"
        "Cite the arxiv_id and quote sparingly."
    )
    return [{"role": "user", "content": {"type": "text", "text": user_text}}]


def _literature_review(args: dict[str, str]) -> list[dict[str, Any]]:
    topic = args.get("topic", "").strip()
    max_papers = args.get("max_papers", "8").strip() or "8"
    user_text = (
        f"Draft a literature review outline on the topic: {topic!r}.\n\n"
        f"Step 1: call `library_search` with the topic to see what's already "
        f"saved locally. If the local library is sparse, call `search_papers` "
        f"with relevant categories and pick the top {max_papers} most "
        f"relevant papers; add them to the library with `library_add` so the "
        f"review is reproducible.\n\n"
        "Step 2: for each paper, briefly note: problem framing, method, key "
        "finding, and how it relates to the others.\n\n"
        "Step 3: produce a final outline with sections (motivation → "
        "methodological families → open problems) and a per-section citation "
        "list using arxiv_ids."
    )
    return [{"role": "user", "content": {"type": "text", "text": user_text}}]


def _compare(args: dict[str, str]) -> list[dict[str, Any]]:
    a = args.get("arxiv_id_a", "").strip()
    b = args.get("arxiv_id_b", "").strip()
    user_text = (
        f"Compare the methods of {a!r} and {b!r}.\n\n"
        "Use `get_paper` and, when needed, `extract_paper_text` (page_end=6 "
        "is usually enough for the methods section). Produce a markdown table "
        "with one column per paper and rows for: problem setup, key "
        "assumptions, model/method, training/evaluation regime, headline "
        "result, and explicit limitations. Below the table, write a short "
        "paragraph on what each paper does that the other doesn't."
    )
    return [{"role": "user", "content": {"type": "text", "text": user_text}}]
