"""Pages added, changed and deleted, against the running stack."""

import json
import urllib.request
import uuid

import pytest
import stack


def indexed(page):
    """The page's passages in order, straight from the index."""
    body = {
        "size": 100,
        "query": {"term": {"page": page}},
        "sort": ["number"],
        "_source": ["agency", "title", "text"],
    }
    request = urllib.request.Request(
        f"{stack.search_url()}/passages/_search",
        json.dumps(body).encode(),
        {"content-type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return [hit["_source"] for hit in json.load(response)["hits"]["hits"]]


def put(page, text):
    stack.client("s3").put_object(Bucket=stack.BUCKET, Key=f"va/{page}.txt", Body=text.encode())


def remove(page):
    stack.client("s3").delete_object(Bucket=stack.BUCKET, Key=f"va/{page}.txt")
    stack.until(lambda: not indexed(page))


@pytest.fixture
def page():
    name = f"test-{uuid.uuid4().hex[:8]}"
    yield name
    remove(name)


def test_a_page_is_indexed_replaced_and_removed(page):
    put(page, "First title\n\n" + "\n\n".join(f"Part {n}. " + "word " * 180 for n in range(4)))
    first = stack.until(lambda: indexed(page))
    assert [p["text"].split(".")[0] for p in first] == ["Part 0", "Part 1", "Part 2", "Part 3"]
    assert {(p["agency"], p["title"]) for p in first} == {("va", "First title")}

    put(page, "Second title\n\nOnly this is left.")
    changed = [{"agency": "va", "title": "Second title", "text": "Only this is left."}]
    stack.until(lambda: indexed(page) == changed)

    remove(page)
