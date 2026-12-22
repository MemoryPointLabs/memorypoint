"""Text and source files with line locations."""

import re

from memorypoint.domain.documents.models import Block, Document

CODE_TYPES = frozenset(
    """
.py .pyi .c .h .cc .cpp .hpp .cs .go .rs .java .scala .kt .kts .swift .m .ts .tsx
.js .jsx .mjs .cjs .vue .svelte .rb .php .pl .sh .bash .zsh .ps1 .lua .sql .r .dart
.html .xml .xsd .css .scss .json .jsonl .yaml .yml .toml .ini .graphql .proto .ex .exs
""".split()
)
CODE_HEADER = re.compile(
    r"^(?:async\s+)?(?:def|class|function|func|fn|interface|struct)\s+\w+"
)


def decode(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    text = raw.decode("utf-8-sig")
    if "\x00" in text:
        raise ValueError("binary data in a text file")
    return text


def prose(text: str, section: str = "", code: bool = False) -> list[Block]:
    lines = text.splitlines(keepends=True)
    body: list[Block] = []
    start = 0
    for index, line in enumerate(lines):
        header = CODE_HEADER.match(line) if code else None
        if header or not line.strip():
            if index > start:
                body.append(
                    Block(
                        "".join(lines[start:index]),
                        f"line {start + 1}",
                        section,
                        "code" if code else "text",
                    )
                )
            start = index
            if header:
                section = header.group()
    if start < len(lines):
        body.append(
            Block(
                "".join(lines[start:]),
                f"line {start + 1}",
                section,
                "code" if code else "text",
            )
        )
    return body


def plain_text(raw: bytes) -> Document:
    return Document(prose(decode(raw)))


def code(raw: bytes) -> Document:
    return Document(prose(decode(raw), code=True))
