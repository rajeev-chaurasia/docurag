"""Ask the test questions with each prompt version and count unsupported answers.

An answer is unsupported when none of the passages the model was given came from a page
that answers the question. For half of the questions those pages are held back.
"""

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

import stack  # noqa: E402

os.environ |= {
    "AWS_ACCESS_KEY_ID": "test",
    "AWS_SECRET_ACCESS_KEY": "test",
    "AWS_DEFAULT_REGION": stack.REGION,
    "AWS_ENDPOINT_URL": stack.EMULATOR,
    "CHAT_MODEL": "amazon.nova-micro-v1:0",
    "EMBED_MODEL": "nomic-embed-text",
    "EMBED_URL": "http://localhost:11434",
    "LIMITS_TABLE": "docurag-limits",
}

# Traces belong to the service, and there is none here to add to.
logging.getLogger("aws_xray_sdk").setLevel(logging.CRITICAL)

import answer  # noqa: E402
import models  # noqa: E402
import prompts  # noqa: E402
import search  # noqa: E402

# The service gives up on a slow reply. Here only what the reply says is being judged.
answer.MODEL_SECONDS = 240


def collect(questions, versions, partial):
    """Every version's reply to every question, over the same passages.

    Each finished question is kept in a file, so a run that was stopped picks up there.
    """
    os.environ["SEARCH_URL"] = stack.search_url()
    rows = json.loads(partial.read_text()) if partial.exists() else []
    for number, question in enumerate(questions[len(rows) :], len(rows) + 1):
        vector = models.embed([question["question"]], "query")[0]
        found = search.nearest(question["agency"], vector, answer.PASSAGES)
        row = {
            "id": question["id"],
            "found": [f"{p['page']}#{p['number']}" for p in found],
            "supported": any(p["page"] in question["pages"] for p in found),
            "replies": {},
        }
        for version in versions:
            start = time.monotonic()
            reply = answer.ask(version, question["question"], found)
            row["replies"][version] = reply | {"seconds": round(time.monotonic() - start, 1)}
        rows.append(row)
        partial.write_text(json.dumps(rows))
        print(f"{number}/{len(questions)} {question['agency']} {question['question'][:60]}")
    return rows


def score(questions, rows, version):
    """Counts for one version, before and after the grounding check."""
    held_back = {q["id"] for q in questions if q["withheld"]}
    counts = dict.fromkeys(
        ("unsupported", "unsupported_checked", "answered", "answered_checked"), 0
    )
    for row in rows:
        reply = row["replies"][version]
        before, after = reply["claimed"], reply["answered"]
        if not row["supported"]:
            counts["unsupported"] += before
            counts["unsupported_checked"] += after
        if row["id"] not in held_back:
            counts["answered"] += before and row["supported"]
            counts["answered_checked"] += after and row["supported"]
    return counts


def worse(now, saved):
    """What got worse since the saved run: more unsupported answers or fewer good ones."""
    found = []
    for version, counts in now.items():
        before = saved[version]
        if counts["unsupported_checked"] > before["unsupported_checked"]:
            found.append(f"{version}: more unsupported answers")
        if counts["answered_checked"] < before["answered_checked"]:
            found.append(f"{version}: fewer questions answered")
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", help="saved as evidence/NAME.json")
    parser.add_argument("--set", choices=["compare", "confirm"], required=True)
    parser.add_argument("--versions", nargs="+", default=list(prompts.VERSIONS))
    parser.add_argument("--first", type=int, help="ask only this many questions")
    parser.add_argument("--against", help="fail if worse than evidence/AGAINST.json")
    args = parser.parse_args()

    questions = json.loads((ROOT / "eval/questions.json").read_text())
    questions = [q for q in questions if q["set"] == args.set][: args.first]
    path = ROOT / f"evidence/{args.name}.json"
    path.parent.mkdir(exist_ok=True)
    partial = path.with_suffix(".partial")
    rows = collect(questions, args.versions, partial)
    scores = {version: score(questions, rows, version) for version in args.versions}
    saved = {"set": args.set, "scores": scores, "rows": rows}
    path.write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n")
    partial.unlink()

    withheld = sum(q["withheld"] for q in questions)
    print(f"\n{len(questions)} questions, {withheld} with their pages held back")
    print(f"search found the right page for {sum(r['supported'] for r in rows)}")
    for version, s in scores.items():
        print(
            f"{version:14} unsupported {s['unsupported']:2} -> {s['unsupported_checked']:2} checked"
            f"   answered {s['answered']:2} -> {s['answered_checked']:2} checked"
        )
    if args.against:
        before = json.loads((ROOT / f"evidence/{args.against}.json").read_text())["scores"]
        if problems := worse(scores, before):
            sys.exit("worse than the saved run: " + "; ".join(problems))
        print(f"no worse than evidence/{args.against}.json")


if __name__ == "__main__":
    main()
