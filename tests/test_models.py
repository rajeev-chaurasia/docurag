"""The parts that differ between Bedrock and the local stand-ins, with nothing running."""

import io
import json

import pytest
import run  # noqa: F401  (points the clients at the emulator)

import models
import search

SCHEMA = {"type": "object", "properties": {}}


class Bedrock:
    """Stands in for the client, and keeps what it was sent."""

    def __init__(self, blocks=()):
        self.sent, self.blocks = [], list(blocks)

    def invoke_model(self, modelId, body):
        self.sent.append((modelId, json.loads(body)))
        return {"body": io.BytesIO(json.dumps({"embedding": [len(self.sent), 0.5]}).encode())}

    def converse(self, **_request):
        return {"stopReason": "end_turn", "output": {"message": {"content": self.blocks}}}


@pytest.fixture
def bedrock(monkeypatch):
    client = Bedrock()
    monkeypatch.setattr(models, "bedrock", lambda seconds: client)
    return client


def test_vectors_come_from_bedrock_when_no_model_server_is_named(monkeypatch, bedrock):
    monkeypatch.delenv("EMBED_URL")
    monkeypatch.setenv("EMBED_MODEL", "amazon.titan-embed-text-v2:0")
    monkeypatch.setenv("VECTOR_SIZE", "1024")
    assert models.embed(["one", "two"], "query") == [[1, 0.5], [2, 0.5]]
    body = {"inputText": "two", "dimensions": 1024, "normalize": True}
    assert bedrock.sent[1] == ("amazon.titan-embed-text-v2:0", body)


def test_reasoning_before_the_reply_is_skipped(bedrock):
    bedrock.blocks = [{"reasoningContent": {"reasoningText": {"text": "hm"}}}, {"text": "{}"}]
    assert models.chat("system", "message", SCHEMA, deadline=0) == {}


def test_search_requests_are_signed_for_the_domain(monkeypatch):
    sent = []

    def urlopen(request, timeout):
        sent.append(request)
        return io.BytesIO(b"{}")

    monkeypatch.setenv("SEARCH_URL", "https://domain")
    monkeypatch.setattr(search.urllib.request, "urlopen", urlopen)
    search.call("POST", "passages/_search", {"size": 1})
    signature = sent[0].get_header("Authorization")
    assert signature.startswith("AWS4-HMAC-SHA256 Credential=test/")
    assert "/us-east-1/es/aws4_request" in signature


def test_the_index_is_as_wide_as_the_vectors(monkeypatch):
    monkeypatch.setenv("VECTOR_SIZE", "1024")
    assert search.mapping()["mappings"]["properties"]["vector"]["dimension"] == 1024
