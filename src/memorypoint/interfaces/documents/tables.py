"""Tabular documents with spreadsheet coordinates."""

import csv
import io
from collections.abc import Iterable

from memorypoint.domain.documents.models import Block, Document

from .text import decode


def column_name(number: int) -> str:
    name = ""
    while number:
        number, digit = divmod(number - 1, 26)
        name = chr(65 + digit) + name
    return name


def table(
    rows: Iterable[Iterable[object]],
    label: str,
    section: str = "",
    offset: int = 0,
    column: int = 0,
) -> list[Block]:
    blocks: list[Block] = []
    for row_number, row in enumerate(rows, offset + 1):
        cells = [str(cell) for cell in row]
        if not any(cells):
            continue
        line = "\t".join(cells)
        if not blocks:
            section = (section + " / " + line).strip(" /")
        start = column_name(column + 1)
        end = column_name(column + len(cells))
        blocks.append(
            Block(
                line + "\n",
                f"{label} {start}{row_number}:{end}{row_number}",
                section,
                "row",
            )
        )
    return blocks


def spreadsheet(raw: bytes) -> Document:
    from python_calamine import load_workbook

    blocks: list[Block] = []
    with load_workbook(io.BytesIO(raw)) as book:
        for name in book.sheet_names:
            sheet = book.get_sheet_by_name(name)
            row, column = sheet.start or (0, 0)
            blocks.extend(table(sheet.to_python(), name, name, row, column))
    return Document(blocks)


def csv_document(raw: bytes) -> Document:
    text = decode(raw)
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = csv.reader(io.StringIO(text, newline=""), dialect, strict=True)
    return Document(table(rows, "CSV"))
