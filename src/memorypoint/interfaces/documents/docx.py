"""Word paragraphs, heading hierarchy and tables."""

import io
import re
from xml.etree import ElementTree
from zipfile import ZipFile

from memorypoint.domain.documents.models import Block, Document

from .tables import table

WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def word_text(paragraph: ElementTree.Element) -> str:
    return "".join(
        (n.text or "")
        if n.tag == WORD + "t"
        else "\n"
        if n.tag == WORD + "br"
        else "\t"
        if n.tag == WORD + "tab"
        else ""
        for n in paragraph.iter()
    )


def read_docx(raw: bytes) -> Document:
    with ZipFile(io.BytesIO(raw)) as doc:
        body = ElementTree.fromstring(doc.read("word/document.xml")).find(WORD + "body")
    if body is None:
        raise ValueError("DOCX has no document body")
    blocks: list[Block] = []
    headings: dict[int, str] = {}
    for number, element in enumerate(body, 1):
        if element.tag == WORD + "p":
            line = word_text(element)
            style = element.find(f"{WORD}pPr/{WORD}pStyle")
            if style is not None:
                depth = re.fullmatch(
                    r"Heading\s*(\d+)", style.get(WORD + "val", ""), re.I
                )
                if depth:
                    level = int(depth[1])
                    headings = {k: v for k, v in headings.items() if k < level}
                    headings[level] = line
            blocks.append(
                Block(line + "\n", f"paragraph {number}", " / ".join(headings.values()))
            )
        elif element.tag == WORD + "tbl":
            rows = (
                [word_text(c) for c in r.findall(WORD + "tc")]
                for r in element.findall(WORD + "tr")
            )
            blocks.extend(table(rows, f"table {number}", " / ".join(headings.values())))
    return Document(blocks)
