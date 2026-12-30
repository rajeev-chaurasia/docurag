"""Send real questions from several users at once and record what each one got back.

Every user keeps asking until the time is up, waiting for one reply before the next question.
"""

import json
import statistics
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.append(str(ROOT / "tests"))

import stack  # noqa: E402

USERS = (1, 2, 4)
SECONDS = 60


def user(number, questions, stop):
    """Statuses and times for one user. A new name each question keeps the limit out of it."""
    seen = []
    for turn in range(number, len(questions), max(USERS)):
        if time.monotonic() > stop:
            break
        question = questions[turn]
        reader = stack.reader(question["agency"], f"load-{int(time.time())}-{turn}")
        start = time.monotonic()
        status, body, _ = stack.ask(question["agency"], question["question"], reader)
        seconds = round(time.monotonic() - start, 2)
        seen.append({"status": status, "answered": body.get("answered"), "seconds": seconds})
    return seen


def main():
    questions = json.loads((ROOT / "eval/questions.json").read_text())
    # Agencies take turns, so neighbours do not share passages the model has just read.
    questions = [q for start in range(7) for q in questions[start::7]]
    stack.api_id()
    results = {}
    for users in USERS:
        begin = time.monotonic()
        with ThreadPoolExecutor(users) as pool:
            jobs = [pool.submit(user, n, questions, begin + SECONDS) for n in range(users)]
            seen = [reply for job in jobs for reply in job.result()]
        minutes = (time.monotonic() - begin) / 60
        good = sorted(r["seconds"] for r in seen if r["status"] == 200)
        results[users] = {
            "statuses": Counter(str(r["status"]) for r in seen),
            "per_minute": round(len(good) / minutes, 1),
            "median_seconds": statistics.median(good) if good else None,
            "slowest_seconds": good[-1] if good else None,
            "replies": seen,
        }
        summary = {k: v for k, v in results[users].items() if k != "replies"}
        print(f"{users} at once: {json.dumps(summary)}", flush=True)
    (ROOT / "evidence/load.json").write_text(json.dumps(results, indent=1) + "\n")


if __name__ == "__main__":
    main()
