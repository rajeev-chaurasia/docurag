"""The two models: one turns text into vectors for search, the other writes answers."""

import json
import os
import urllib.request

import boto3
from botocore.config import Config

# An answer takes two calls and API Gateway gives up after 29 seconds, so a slow call is
# dropped in time to say so instead of leaving the caller with a bare timeout.
bedrock = boto3.client(
    "bedrock-runtime", config=Config(read_timeout=12, retries={"total_max_attempts": 1})
)


def embed(texts, task):
    """Vectors for texts. The model wants to be told whether each is a document or a query."""
    body = {"model": os.environ["EMBED_MODEL"], "input": [f"search_{task}: {t}" for t in texts]}
    request = urllib.request.Request(
        f"{os.environ['EMBED_URL']}/api/embed",
        data=json.dumps(body).encode(),
        headers={"content-type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=25) as response:
        return json.load(response)["embeddings"]


def chat(system, message, schema):
    """The model's reply in the shape the schema asks for, or None if it was cut off."""
    structure = {"jsonSchema": {"name": "reply", "schema": json.dumps(schema)}}
    response = bedrock.converse(
        modelId=os.environ["CHAT_MODEL"],
        system=[{"text": system}],
        messages=[{"role": "user", "content": [{"text": message}]}],
        inferenceConfig={"temperature": 0, "maxTokens": 500},
        outputConfig={"textFormat": {"type": "json_schema", "structure": structure}},
    )
    if response["stopReason"] != "end_turn":
        return None
    return json.loads(response["output"]["message"]["content"][0]["text"])
