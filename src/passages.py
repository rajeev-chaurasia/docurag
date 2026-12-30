"""Split a help page into passages small enough to search and to quote from."""

import re

LIMIT = 1000


def pieces(text, limit):
    """Paragraphs, with any that are too long cut between sentences."""
    for paragraph in re.split(r"\n\s*\n", text):
        paragraph = paragraph.strip()
        while len(paragraph) > limit:
            # The last sentence end inside the limit, or the last space if there is none.
            ends = [m.end() for m in re.finditer(r"[.?!] ", paragraph[:limit])]
            cut = ends[-1] if ends else paragraph.rfind(" ", 0, limit) + 1 or limit
            yield paragraph[:cut].strip()
            paragraph = paragraph[cut:].strip()
        if paragraph:
            yield paragraph


def split(page, limit=LIMIT):
    """The page's title and its passages. The first line is the title."""
    title, _, text = page.partition("\n")
    passages, current = [], ""
    for piece in pieces(text, limit):
        if current and len(current) + len(piece) + 1 > limit:
            passages.append(current)
            current = ""
        current = f"{current}\n{piece}".strip()
    if current:
        passages.append(current)
    return title.strip(), passages
