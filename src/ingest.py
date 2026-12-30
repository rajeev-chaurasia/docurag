"""Index a page when it lands in the bucket, and drop it when it is deleted."""

import json
import os
import urllib.parse

import boto3

import models
import passages
import search

s3 = boto3.client("s3")


def handler(batch, _context):
    failures = []
    for record in batch["Records"]:
        try:
            # A test notification from S3 has no records.
            for change in json.loads(record["body"]).get("Records", []):
                apply(change)
        except Exception as error:
            print(json.dumps({"failed": record["messageId"], "error": repr(error)}))
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}


def apply(change):
    key = urllib.parse.unquote_plus(change["s3"]["object"]["key"])
    agency, name = key.split("/")
    page = name.removesuffix(".txt")
    search.create_index()
    # Notifications can arrive late or out of order, so the bucket decides, not the event.
    try:
        body = s3.get_object(Bucket=os.environ["BUCKET"], Key=key)["Body"].read().decode()
    except s3.exceptions.NoSuchKey:
        search.replace_page(agency, page, "", [], [])
        return
    title, texts = passages.split(body)
    vectors = models.embed([f"{title}\n{text}" for text in texts], "document") if texts else []
    search.replace_page(agency, page, title, texts, vectors)
