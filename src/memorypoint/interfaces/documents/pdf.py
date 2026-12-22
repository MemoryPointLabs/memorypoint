"""PDF text and page-level warnings."""

import io

from memorypoint.domain.documents.models import Block, Document


def read_pdf(raw: bytes) -> Document:
    from pypdf import PdfReader

    if b"%PDF-" not in raw[:1024]:
        raise ValueError("Missing PDF header")
    reader = PdfReader(io.BytesIO(raw))
    blocks: list[Block] = []
    missing: list[str] = []
    for page_number, page in enumerate(reader.pages, 1):
        text = page.extract_text()
        if not text.strip():
            missing.append(str(page_number))
            continue
        page_label = f"page {page_number}"
        blocks.append(Block(text + "\n", page_label, page_label, "pdf"))
    warnings = (
        ("No extractable text on pages " + ", ".join(missing),) if missing else ()
    )
    return Document(blocks, warnings=warnings)
