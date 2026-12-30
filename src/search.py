"""The passage index in OpenSearch."""

import json
import os
import urllib.error
import urllib.request

INDEX = "passages"
MAPPING = {
    "settings": {"index": {"knn": True, "number_of_shards": 1, "number_of_replicas": 0}},
    "mappings": {
        "properties": {
            "agency": {"type": "keyword"},
            "page": {"type": "keyword"},
            "number": {"type": "integer"},
            "title": {"type": "text"},
            "text": {"type": "text"},
            "vector": {
                "type": "knn_vector",
                "dimension": 768,
                "method": {"name": "hnsw", "engine": "lucene", "space_type": "cosinesimil"},
            },
        }
    },
}


def call(method, path, body=None):
    data = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
    request = urllib.request.Request(
        f"{os.environ['SEARCH_URL']}/{path}",
        data=data,
        method=method,
        headers={"content-type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def create_index(index=INDEX):
    try:
        call("PUT", index, MAPPING)
    except urllib.error.HTTPError as error:
        if b"resource_already_exists_exception" not in error.read():
            raise


def replace_page(agency, page, title, texts, vectors):
    """Write a page's passages and drop any left over from a longer earlier version."""
    lines = []
    for number, (text, vector) in enumerate(zip(texts, vectors, strict=True)):
        lines.append({"index": {"_index": INDEX, "_id": f"{agency}/{page}#{number}"}})
        lines.append(
            {
                "agency": agency,
                "page": page,
                "number": number,
                "title": title,
                "text": text,
                "vector": vector,
            }
        )
    if lines:
        body = "".join(json.dumps(line) + "\n" for line in lines).encode()
        result = call("POST", "_bulk?refresh=true", body)
        if result["errors"]:
            raise RuntimeError(f"could not index {agency}/{page}: {result['items'][0]}")
    leftover = [
        {"term": {"agency": agency}},
        {"term": {"page": page}},
        {"range": {"number": {"gte": len(texts)}}},
    ]
    call("POST", f"{INDEX}/_delete_by_query", {"query": {"bool": {"filter": leftover}}})


def nearest(agency, vector, count, index=INDEX):
    """The passages closest in meaning, from this agency's pages only."""
    knn = {"vector": vector, "k": count, "filter": {"term": {"agency": agency}}}
    return hits({"knn": {"vector": knn}}, count, index)


def hits(query, count, index=INDEX):
    body = {"size": count, "query": query, "_source": {"excludes": ["vector"]}}
    return [hit["_source"] for hit in call("POST", f"{index}/_search", body)["hits"]["hits"]]
