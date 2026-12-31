"""Send real questions to the running stack and record what each one got back.

uv run load/run.py                                            1, 2 and 4 users, each waiting
                                                              for one reply before the next
PROFILE=name uv run load/run.py [--rate 8] [--seconds 300]    a fixed number a second on AWS
"""

import argparse
import json
import math
import statistics
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.append(str(ROOT / "tests"))

import stack  # noqa: E402

USERS = (1, 2, 4)
SECONDS = 60
# Enough threads that a question is never sent late because earlier ones are still open.
AT_ONCE = 200


def send(question, name):
    """One question from a user of its own, which keeps the limit for each user out of it."""
    reader = stack.reader(question["agency"], name)
    start = time.monotonic()
    try:
        status, body, _ = stack.ask(question["agency"], question["question"], reader)
    except OSError as error:
        status, body = type(error).__name__, {}
    seconds = round(time.monotonic() - start, 2)
    return {"status": status, "answered": body.get("answered"), "seconds": seconds}


def user(number, questions, stop):
    """Statuses and times for one user."""
    seen = []
    for turn in range(number, len(questions), max(USERS)):
        if time.monotonic() > stop:
            break
        seen.append(send(questions[turn], f"load-{int(time.time())}-{turn}"))
    return seen


def users_at_once(questions):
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
    return results


def fixed_rate(questions, rate, seconds):
    """Questions sent on a clock, whether or not earlier ones have been answered."""
    run, begin = f"load-{int(time.time())}", time.monotonic() + 1
    open_now, most, lock = 0, 0, threading.Lock()

    def one(turn):
        nonlocal open_now, most
        time.sleep(max(0, begin + turn / rate - time.monotonic()))
        late = time.monotonic() - begin - turn / rate
        with lock:
            open_now += 1
            most = max(most, open_now)
        reply = send(questions[turn % len(questions)], f"{run}-{turn}")
        with lock:
            open_now -= 1
        return reply | {"late": round(late, 2)}

    with ThreadPoolExecutor(AT_ONCE) as pool:
        seen = list(pool.map(one, range(rate * seconds)))
    good = sorted(r["seconds"] for r in seen if r["status"] == 200)
    return {
        "on": date.today().isoformat(),
        "per_second": rate,
        "seconds": seconds,
        "questions": len(seen),
        "different_questions": min(len(questions), len(seen)),
        "statuses": Counter(str(r["status"]) for r in seen),
        "answered": sum(r["answered"] is True for r in seen),
        "p50_seconds": percentile(good, 0.50),
        "p95_seconds": percentile(good, 0.95),
        "p99_seconds": percentile(good, 0.99),
        "slowest_seconds": good[-1],
        "most_open_at_once": most,
        "latest_start_seconds": max(r["late"] for r in seen),
        "replies": [[r["status"], r["answered"], r["seconds"]] for r in seen],
    }


def percentile(values, share):
    """Nearest rank: the smallest value at or above that share of the samples."""
    return values[math.ceil(share * len(values)) - 1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rate", type=int, default=8)
    parser.add_argument("--seconds", type=int, default=300)
    parser.add_argument("--name", default="load-aws")
    args = parser.parse_args()
    questions = json.loads((ROOT / "eval/questions.json").read_text())
    # Agencies take turns, so neighbours do not share passages the model has just read.
    questions = [q for start in range(7) for q in questions[start::7]]
    stack.api_id()
    if not stack.PROFILE:
        results = json.dumps(users_at_once(questions), indent=1)
        (ROOT / "evidence/load.json").write_text(results + "\n")
        return
    results = fixed_rate(questions, args.rate, args.seconds)
    (ROOT / f"evidence/{args.name}.json").write_text(json.dumps(results) + "\n")
    print(json.dumps({k: v for k, v in results.items() if k != "replies"}, indent=1))


if __name__ == "__main__":
    main()
