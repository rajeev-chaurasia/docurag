"""Talk to the deployed stack: AWS when PROFILE names a CLI profile, else the emulator.

Without PROFILE the keys and endpoint are fixed dummies that cannot reach AWS.
"""

import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from functools import cache

import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.credentials import Credentials

PROFILE = os.environ.get("PROFILE")
if PROFILE:
    URL, REGION = None, "us-east-2"
    session = boto3.Session(profile_name=PROFILE, region_name=REGION)
else:
    URL, REGION = "http://localhost:4566", "us-east-1"
    session = boto3.Session("test", "test", region_name=REGION)


@cache
def client(service):
    return session.client(service, endpoint_url=URL)


@cache
def account():
    return client("sts").get_caller_identity()["Account"]


@cache
def bucket():
    # Bucket names are shared by every AWS customer, so there it carries the account.
    return f"docurag-pages-{account()}" if PROFILE else "docurag-pages"


def settings():
    """What the functions' code needs in the environment when it runs on this computer."""
    shared = {
        "AWS_DEFAULT_REGION": REGION,
        "CHAT_MODEL": "qwen.qwen3-32b-v1:0",
        "LIMITS_TABLE": "docurag-limits",
    }
    if PROFILE:
        titan = {"EMBED_MODEL": "amazon.titan-embed-text-v2:0", "VECTOR_SIZE": "1024"}
        return shared | titan | {"AWS_PROFILE": PROFILE}
    return shared | {
        "AWS_ACCESS_KEY_ID": "test",
        "AWS_SECRET_ACCESS_KEY": "test",
        "AWS_ENDPOINT_URL": URL,
        "EMBED_MODEL": "nomic-embed-text",
        "EMBED_URL": "http://localhost:11434",
        "VECTOR_SIZE": "768",
    }


@cache
def api_id():
    apis = client("apigateway").get_rest_apis()["items"]
    return next(api["id"] for api in apis if api["name"] == "docurag")


@cache
def search_url():
    """Where this computer reaches the domain. The emulated one's address is inside Docker."""
    if PROFILE:
        domain = client("opensearch").describe_domain(DomainName="docurag")["DomainStatus"]
        return f"https://{domain['Endpoint']}"
    ports = subprocess.run(
        ["docker", "port", f"floci-aws-opensearch-000000000000-{REGION}-docurag", "9200"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return f"http://{ports.split()[0]}"


def reader(agency, user):
    """Credentials for a user signed in as this agency's reader."""
    role = f"arn:aws:iam::{account()}:role/docurag-{agency}-reader"
    got = client("sts").assume_role(RoleArn=role, RoleSessionName=user)["Credentials"]
    return Credentials(got["AccessKeyId"], got["SecretAccessKey"], got["SessionToken"])


def ask(agency, question, credentials=None):
    """Status, body and headers for a question sent to the API."""
    api = f"https://{api_id()}.execute-api.{REGION}.amazonaws.com"
    if not PROFILE:
        api = f"{URL}/execute-api/{api_id()}"
    url = f"{api}/live/{agency}/answers"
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
    # Metrics, alarms and traces take minutes to show up on AWS.
    seconds *= 4 if PROFILE else 1
    deadline = time.monotonic() + seconds
    while not (result := check()):
        if time.monotonic() > deadline:
            raise AssertionError(f"still waiting after {seconds} s")
        time.sleep(0.5)
    return result
