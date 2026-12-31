"""Save answers from the deployed service for the web page: PROFILE=name uv run web/record.py.

The page opens with the first one, and shows only these when the service is switched off.
"""

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.append(str(ROOT / "tests"))

import stack  # noqa: E402

QUESTIONS = [
    ("dmv", "Do I need insurance to register my vehicle?"),
    ("ssa", "Is it possible to work while receiving benefits?"),
    ("dmv", "How do I renew my passport?"),
    ("studentaid", "Can I deduct student loan interest on my taxes?"),
    ("va", "Can I get help paying for college?"),
]


def main():
    answers = []
    for agency, question in QUESTIONS:
        status, body, _ = stack.ask(agency, question, stack.reader(agency, "record"))
        if status != 200:
            raise SystemExit(f"{question} got {status}: {body}")
        answers.append({"agency": agency, "question": question, **body})
        print(body["answered"], question)
    today = date.today()
    saved = {"on": f"{today.day} {today:%B %Y}", "answers": answers}
    (ROOT / "web/src/recorded.json").write_text(json.dumps(saved, indent=1) + "\n")


if __name__ == "__main__":
    main()
