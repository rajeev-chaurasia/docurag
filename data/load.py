"""Upload the pages to the bucket, except those held back to make questions unanswerable."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.append(str(ROOT / "tests"))

import stack  # noqa: E402


def held_back():
    questions = json.loads((ROOT / "eval/questions.json").read_text())
    return {(q["agency"], page) for q in questions if q["withheld"] for page in q["pages"]}


def searched():
    """The files of every page that is not held back."""
    skip = held_back()
    files = sorted((ROOT / "data/pages").glob("*/*.txt"))
    return [path for path in files if (path.parent.name, path.stem) not in skip]


def main():
    files = searched()

    def upload(path):
        key = f"{path.parent.name}/{path.name}"
        stack.client("s3").put_object(Bucket=stack.bucket(), Key=key, Body=path.read_bytes())

    stack.client("s3")
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(upload, files))
    print(f"uploaded {len(files)} pages, held back {len(held_back())}")
    stack.until(lambda: stack.waiting("docurag-ingest") == 0, seconds=900)
    print(f"indexed, {stack.waiting('docurag-ingest-dead')} failed")


if __name__ == "__main__":
    main()
