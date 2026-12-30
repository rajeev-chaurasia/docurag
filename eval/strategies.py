"""Compare ways to split and search the pages, on questions no other test uses.

Each question's right answer is its page's title, because the site keeps near-identical
copies of some pages. The held-back pages are left out, as they are in the service.
"""

import json
import os
import random
import statistics
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import run  # noqa: F401  (points the clients at the emulator)
import stack

ROOT = Path(__file__).parent.parent
sys.path.append(str(ROOT / "data"))

import fetch  # noqa: E402

import load  # noqa: E402
import models  # noqa: E402
import passages  # noqa: E402
import search  # noqa: E402

SIZES = (500, 1000, 2000)
PER_AGENCY = 75
DEPTH = 30


def by_meaning(agency, _question, vector, index):
    return search.nearest(agency, vector, DEPTH, index)


def by_words(agency, question, _vector, index):
    match = {"multi_match": {"query": question, "fields": ["title", "text"]}}
    query = {"bool": {"filter": {"term": {"agency": agency}}, "must": match}}
    return search.hits(query, DEPTH, index)


def by_both(*args):
    """One list from two. A passage's score adds up its place in each."""
    passages, scores = {}, Counter()
    for results in (by_meaning(*args), by_words(*args)):
        for place, passage in enumerate(results):
            key = passage["page"], passage["number"]
            passages[key] = passage
            scores[key] += 1 / (60 + place)
    return [passages[key] for key, _ in scores.most_common()]


STRATEGIES = {"meaning": by_meaning, "words": by_words, "both": by_both}


def pages():
    held_back = load.held_back()
    for path in sorted((ROOT / "data/pages").glob("*/*.txt")):
        if (path.parent.name, path.stem) not in held_back:
            yield path.parent.name, path.stem, path.read_text()


def build(size):
    """An index of every page cut to this size. One left from an earlier run is reused."""
    index = f"passages-{size}"
    rows = []
    for agency, page, text in pages():
        title, texts = passages.split(text, size)
        rows += [
            {"agency": agency, "page": page, "number": n, "title": title, "text": t}
            for n, t in enumerate(texts)
        ]
    search.create_index(index)
    if search.call("GET", f"{index}/_count")["count"] == len(rows):
        return index
    for start in range(0, len(rows), 64):
        batch = rows[start : start + 64]
        vectors = models.embed([f"{r['title']}\n{r['text']}" for r in batch], "document")
        lines = []
        for row, vector in zip(batch, vectors, strict=True):
            key = f"{row['agency']}/{row['page']}#{row['number']}"
            lines += [{"index": {"_index": index, "_id": key}}, row | {"vector": vector}]
        body = "".join(json.dumps(line) + "\n" for line in lines).encode()
        if search.call("POST", "_bulk?refresh=true", body)["errors"]:
            raise SystemExit(f"could not index into {index}")
    return index


def questions():
    """Opening questions people asked, with the title of the page that answers each."""
    used = {q["question"] for q in json.loads((ROOT / "eval/questions.json").read_text())}
    titles = {(a, p): text.split("\n", 1)[0].strip() for a, p, text in pages()}
    found = {agency: {} for agency in ("dmv", "ssa", "studentaid", "va")}
    for split in ("train", "validation", "test"):
        for agency, dialogues in fetch.read(f"multidoc2dial_dial_{split}")["dial_data"].items():
            for dialogue in dialogues:
                first, second = dialogue["turns"][:2]
                text = first["utterance"].strip()
                page = (agency, fetch.page_name(first["references"][0]["doc_id"]))
                if (
                    first["role"] == "user"
                    and second["da"] == "respond_solution"
                    and "?" in text
                    and len(text.split()) >= 8
                    and text not in used
                    and page in titles
                ):
                    found[agency][text] = titles[page]
    rng = random.Random(1)
    return [
        (agency, *pair)
        for agency, pairs in found.items()
        for pair in rng.sample(sorted(pairs.items()), PER_AGENCY)
    ]


def measure(index, strategy, asked, vectors):
    def one(item):
        (agency, question, title), vector = item
        start = time.perf_counter()
        results = STRATEGIES[strategy](agency, question, vector, index)
        seconds = time.perf_counter() - start
        return next((n for n, p in enumerate(results, 1) if p["title"] == title), None), seconds

    with ThreadPoolExecutor(4) as pool:
        done = list(pool.map(one, zip(asked, vectors, strict=True)))
    places = [place for place, _ in done]
    return {
        "first": sum(p == 1 for p in places),
        "top_5": sum(p is not None and p <= 5 for p in places),
        "top_8": sum(p is not None and p <= 8 for p in places),
        "milliseconds": round(1000 * statistics.median(s for _, s in done), 1),
        "places": places,
    }


def main():
    os.environ["SEARCH_URL"] = stack.search_url()
    asked = questions()
    vectors = []
    for start in range(0, len(asked), 50):
        vectors += models.embed([q for _, q, _ in asked[start : start + 50]], "query")
    results = {}
    print(f"{len(asked)} questions\n{'size':>5} {'search':8} first top5 top8   ms")
    for size in SIZES:
        index = build(size)
        for strategy in STRATEGIES:
            r = measure(index, strategy, asked, vectors)
            results[f"{size} {strategy}"] = r
            counts = f"{r['first']:5} {r['top_5']:4} {r['top_8']:4} {r['milliseconds']:4.0f}"
            print(f"{size:5} {strategy:8} {counts}", flush=True)
    saved = {"questions": [q for _, q, _ in asked], "results": results}
    (ROOT / "evidence/strategies.json").write_text(json.dumps(saved, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
