"""The passage index in OpenSearch."""

import json
import os
import urllib.error
import urllib.request

import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

INDEX = "passages"
session = boto3.Session()


def mapping():
    vector = {
        "type": "knn_vector",
        "dimension": int(os.environ["VECTOR_SIZE"]),
        "method": {"name": "hnsw", "engine": "lucene", "space_type": "cosinesimil"},
    }
    fields = {
        "agency": {"type": "keyword"},
        "page": {"type": "keyword"},
        "number": {"type": "integer"},
        "title": {"type": "text"},
        "text": {"type": "text"},
        "vector": vector,
    }
    return {
        "settings": {"index": {"knn": True, "number_of_shards": 1, "number_of_replicas": 0}},
        "mappings": {"properties": fields},
    }


def call(method, path, body=None):
    """Send a request signed as whoever runs this, which is how the domain knows a caller."""
    data = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
    url = f"{os.environ['SEARCH_URL']}/{path}"
    signed = AWSRequest(method, url, data=data, headers={"content-type": "application/json"})
    credentials = session.get_credentials().get_frozen_credentials()
    SigV4Auth(credentials, "es", session.region_name).add_auth(signed)
    request = urllib.request.Request(url, data, dict(signed.headers), method=method)
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def create_index(index=INDEX):
    try:
        call("PUT", index, mapping())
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
