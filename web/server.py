"""Serve the web page, and pass its questions to the deployed API.

The browser never holds a key. Each question is signed here as the reader of the agency
it was asked about, so the API applies the same rules it applies to everyone.
"""

import json
import mimetypes
import sys
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.append(str(ROOT / "tests"))

import stack  # noqa: E402

PORT = 8100
BUILT = ROOT / "web/dist"
EXAMPLE = "389cc90c"

titles = {}


def read(key):
    got = stack.client("s3").get_object(Bucket=stack.bucket(), Key=key)
    return got["Body"].read().decode()


def pages():
    """Every page in the bucket by agency. A title is read again only if its page changed."""
    listed = stack.client("s3").get_paginator("list_objects_v2").paginate(Bucket=stack.bucket())
    found = [item for part in listed for item in part.get("Contents", [])]

    def title(item):
        version = item["Key"], item["ETag"]
        if version not in titles:
            titles[version] = read(item["Key"]).split("\n")[0].split(" | ")[0].strip()
        return titles[version]

    with ThreadPoolExecutor(8) as pool:
        named = list(zip(found, pool.map(title, found), strict=True))
    agencies = {}
    for item, name in named:
        agency, file = item["Key"].split("/")
        agencies.setdefault(agency, []).append({"page": file.removesuffix(".txt"), "title": name})
    return agencies


def example():
    """A reply recorded by the evaluation, to show before anything is asked."""
    rows = json.loads((ROOT / "evidence/compare.json").read_text())["rows"]
    row = next(row for row in rows if row["id"] == EXAMPLE)
    questions = json.loads((ROOT / "eval/questions.json").read_text())
    question = next(q for q in questions if q["id"] == EXAMPLE)
    reply = row["replies"]["quote-after"]
    searched = [name.split("#")[0] for name in row["found"]]
    return {
        "agency": question["agency"],
        "question": question["question"],
        "answered": True,
        "answer": reply["reply"],
        "sources": [
            {"page": searched[item["passage"] - 1], "quote": item["quote"]}
            for item in reply["evidence"]
        ],
        "searched": list(dict.fromkeys(searched)),
    }


class Handler(BaseHTTPRequestHandler):
    def parse_request(self):
        """Refuse a site that points its own name at this computer to borrow these keys."""
        if not super().parse_request():
            return False
        if self.headers.get("host") in (f"localhost:{PORT}", f"127.0.0.1:{PORT}"):
            return True
        self.send_error(403)
        return False

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/start":
            return self.reply(200, {"pages": pages(), "example": example()})
        if path.startswith("/api/pages/"):
            key = urllib.parse.unquote(path.removeprefix("/api/pages/")) + ".txt"
            try:
                return self.reply(200, {"text": read(key)})
            except stack.client("s3").exceptions.NoSuchKey:
                return self.reply(404, {"error": "no such page"})
        file = (BUILT / path.lstrip("/")).resolve()
        if path == "/":
            file = BUILT / "index.html"
        if not file.is_relative_to(BUILT) or not file.is_file():
            return self.reply(404, {"error": "not found"})
        return self.send(200, file.read_bytes(), mimetypes.guess_type(file)[0])

    def do_POST(self):
        # A page on another site cannot send this type without the browser asking first.
        if self.headers.get("content-type") != "application/json":
            return self.reply(415, {"error": "send JSON"})
        agency = self.path.removeprefix("/api/ask/")
        question = json.loads(self.rfile.read(int(self.headers["content-length"])))["question"]
        status, body, headers = stack.ask(agency, question, stack.reader(agency, "web"))
        wait = {"retry-after": headers["retry-after"]} if headers.get("retry-after") else {}
        return self.reply(status, body, wait)

    def reply(self, status, body, headers=None):
        self.send(status, json.dumps(body).encode(), "application/json", headers)

    def send(self, status, body, kind, headers=None):
        self.send_response(status)
        for name, value in {"content-type": kind, **(headers or {})}.items():
            self.send_header(name, value)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        """Questions are never logged, here or in the service."""


if __name__ == "__main__":
    print(f"http://localhost:{PORT}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
