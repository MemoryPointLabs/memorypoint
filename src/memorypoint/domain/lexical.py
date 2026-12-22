"""FTS projections. Original punctuation and spelling stay in source passages."""

import re
import unicodedata
from collections.abc import Iterator

IDEOGRAPHS = re.compile(
    r"[\u3400-\u9fff\uf900-\ufaff\U00020000-\U000323af\u3040-\u30ff]+"
)
IDENTIFIER = re.compile(r"(?<![^\W_])[^\W_]+[./_:+#-][\w.+:#/-]*", re.UNICODE)
CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def folded(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold().replace("i\u0307", "i")


def identifiers(text: str) -> Iterator[str]:
    """Technical names with the same punctuation rules as the search index."""
    for technical in IDENTIFIER.findall(text):
        identifier = technical.rstrip(".")
        if any(c in identifier for c in "._/+:#-"):
            yield identifier


def word_terms(text: str) -> Iterator[str]:
    """The contiguous part of an FTS projection, usable for phrase lookups."""
    for term in re.findall(
        r"[^\W_]+", folded(IDEOGRAPHS.sub(lambda m: " " + m[0] + " ", text))
    ):
        if IDEOGRAPHS.fullmatch(term):
            yield from term
            for i in range(len(term) - 1):
                yield term[i : i + 2]
        else:
            yield term
            if "ı" in term:
                yield term.replace("ı", "i")


def terms(text: str) -> Iterator[str]:
    yield from word_terms(text)
    for identifier in identifiers(text):
        yield "id" + folded(identifier).encode().hex()


def projection(text: str) -> str:
    split = CAMEL.sub(" ", text)
    extra = " ".join(terms(split)) if split != text else ""
    return " ".join(terms(text)) + " " + extra


def normalize_text(text: str) -> str:
    """Case, spacing, line breaks and a final dot do not matter."""
    return " ".join(text.lower().split()).removesuffix(".")
