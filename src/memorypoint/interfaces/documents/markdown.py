"""Markdown with headings, properties, tables and outgoing links."""

import re

from markdown_it import MarkdownIt

from memorypoint.domain.documents.models import Block, Document

from .text import decode

LINK = re.compile(r"\[\[([^|\]\n]+)(?:\|[^\]\n]*)?\]\]|\[[^\]\n]*\]\(([^)\n]+)\)")


def read_markdown(raw: bytes) -> Document:
    text = decode(raw)
    lines = text.splitlines(keepends=True)
    metadata = ""
    first = 0
    if lines and lines[0].strip() == "---":
        for i, line in enumerate(lines[1:], 1):
            if line.strip() in ("---", "..."):
                first = i + 1
                metadata = "".join(lines[1:i]).strip()
                break
    parser = MarkdownIt("commonmark").enable("table")
    tokens = parser.parse("".join(lines[first:]))
    headings: dict[int, str] = {}
    blocks: list[Block] = []
    if first:
        blocks.append(Block("".join(lines[:first]), "line 1", "", "properties"))
    cursor = first
    for index, token in enumerate(tokens):
        if not token.map or token.level or token.nesting == -1:
            continue
        start, stop = (n + first for n in token.map)
        if start < cursor:
            continue
        if token.type == "heading_open":
            depth = int(token.tag[1])
            headings = {k: v for k, v in headings.items() if k < depth}
            headings[depth] = tokens[index + 1].content
        section = " / ".join(headings.values())
        kind = {"fence": "code", "code_block": "code", "table_open": "table"}.get(
            token.type, "text"
        )
        if kind == "table" and start + 1 < stop:
            section = (section + " / " + lines[start].strip()).strip(" /")
        blocks.append(
            Block("".join(lines[cursor:stop]), f"line {start + 1}", section, kind)
        )
        cursor = stop
    if cursor < len(lines):
        blocks.append(
            Block(
                "".join(lines[cursor:]),
                f"line {cursor + 1}",
                " / ".join(headings.values()),
            )
        )
    links = tuple(dict.fromkeys(a or b for a, b in LINK.findall(text)))
    return Document(blocks, metadata, links)
