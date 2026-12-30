"""Download MultiDoc2Dial and write each help page as data/pages/AGENCY/NAME.txt."""

import hashlib
import io
import json
import re
import urllib.request
import zipfile
from pathlib import Path

URL = "https://doc2dial.github.io/multidoc2dial/file/multidoc2dial.zip"
SHA256 = "f0c034c249663d7b3cb08b19cf2cc2c3d101372485be982621d4711931a1ce00"
HERE = Path(__file__).parent


def page_name(doc_id):
    """A short file name that stays unique: readable words plus part of a hash."""
    words = re.sub(r"[^a-z0-9]+", "-", doc_id.lower()).strip("-")[:60].strip("-")
    return f"{words}-{hashlib.sha256(doc_id.encode()).hexdigest()[:8]}"


def archive():
    saved = HERE / "download/multidoc2dial.zip"
    if not saved.exists():
        saved.parent.mkdir(exist_ok=True)
        with urllib.request.urlopen(URL, timeout=120) as response:
            saved.write_bytes(response.read())
    data = saved.read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise SystemExit(f"{saved} is not the expected file")
    return zipfile.ZipFile(io.BytesIO(data))


def read(name):
    return json.loads(archive().read(f"multidoc2dial/{name}.json"))


def main():
    count = 0
    for agency, pages in read("multidoc2dial_doc")["doc_data"].items():
        folder = HERE / "pages" / agency
        folder.mkdir(parents=True, exist_ok=True)
        for doc_id, page in pages.items():
            title = page["title"].split("#")[0].strip()
            text = f"{title}\n\n{page['doc_text'].strip()}\n"
            (folder / f"{page_name(doc_id)}.txt").write_text(text)
            count += 1
    print(f"{count} pages")


if __name__ == "__main__":
    main()
