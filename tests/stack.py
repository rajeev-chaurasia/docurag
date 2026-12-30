"""Talk to the deployed stack: the bucket, the queues, the index and the signed API."""

import json
import subprocess
import time
import urllib.error
import urllib.request
from functools import cache

import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.credentials import Credentials

EMULATOR = "http://localhost:4566"
REGION = "us-east-1"
BUCKET = "docurag-pages"


@cache
def client(service):
    return boto3.client(
        service,
        endpoint_url=EMULATOR,
        region_name=REGION,
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )


@cache
def api_id():
    apis = client("apigateway").get_rest_apis()["items"]
    return next(api["id"] for api in apis if api["name"] == "docurag")


@cache
def search_url():
    """Where this computer reaches the domain. Its own address is inside Docker."""
    ports = subprocess.run(
        ["docker", "port", f"floci-aws-opensearch-000000000000-{REGION}-docurag", "9200"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return f"http://{ports.split()[0]}"


@cache
def reader(agency, user):
    """Credentials for a user signed in as this agency's reader."""
    role = f"arn:aws:iam::000000000000:role/docurag-{agency}-reader"
    got = client("sts").assume_role(RoleArn=role, RoleSessionName=user)["Credentials"]
    return Credentials(got["AccessKeyId"], got["SecretAccessKey"], got["SessionToken"])


def ask(agency, question, credentials=None):
    """Status, body and headers for a question sent to the API."""
    url = f"{EMULATOR}/execute-api/{api_id()}/live/{agency}/answers"
    body = json.dumps({"question": question})
    request = AWSRequest("POST", url, data=body, headers={"content-type": "application/json"})
    if credentials:
        SigV4Auth(credentials, "execute-api", REGION).add_auth(request)
    sent = urllib.request.Request(url, body.encode(), dict(request.headers), method="POST")
    try:
        with urllib.request.urlopen(sent, timeout=60) as response:
            return response.status, json.load(response), response.headers
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read()), error.headers


def waiting(queue):
    names = ["ApproximateNumberOfMessages", "ApproximateNumberOfMessagesNotVisible"]
    url = client("sqs").get_queue_url(QueueName=queue)["QueueUrl"]
    got = client("sqs").get_queue_attributes(QueueUrl=url, AttributeNames=names)["Attributes"]
    return sum(int(got[name]) for name in names)


def until(check, seconds=60):
    """Wait for check to return something true, and return it."""
    deadline = time.monotonic() + seconds
    while not (result := check()):
        if time.monotonic() > deadline:
            raise AssertionError(f"still waiting after {seconds} s")
        time.sleep(0.5)
    return result
