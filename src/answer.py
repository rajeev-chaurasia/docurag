"""Answer a question from one agency's pages, or say that they do not answer it."""

import json
import os
import time

from botocore.exceptions import BotoCoreError, ClientError

import grounding
import limits
import models
import prompts
import search
import tracing

PASSAGES = 8
LONGEST_QUESTION = 500

# API Gateway stops waiting after 29 seconds. Writing the answer and all its checks share
# this much, so the caller is told to try again instead of getting a timeout.
MODEL_SECONDS = 26


# What a caller sees when the model, the search or the limit table does not respond.
UNAVAILABLE = (OSError, BotoCoreError, ClientError)


def handler(event, _context):
    """Answer, and log one line with the outcome. Questions and users are never logged."""
    start = time.monotonic()
    agency = event["pathParameters"]["agency"]
    with tracing.segment("docurag-answer", event["headers"].get("X-Amzn-Trace-Id")):
        try:
            outcome, response = reply_to(event, agency)
        except UNAVAILABLE as error:
            print(json.dumps({"error": type(error).__name__, "detail": str(error)}))
            body = {"error": "temporarily unavailable, try again"}
            outcome, response = "failed", respond(503, body, {"retry-after": "5"})
    milliseconds = round(1000 * (time.monotonic() - start))
    print(json.dumps({"outcome": outcome, "agency": agency, "milliseconds": milliseconds}))
    return response


def reply_to(event, agency):
    """The outcome in a word, for the log, and the response."""
    try:
        question = json.loads(event["body"] or "")["question"].strip()
    except (ValueError, KeyError, TypeError, AttributeError):
        question = ""
    if not 0 < len(question) <= LONGEST_QUESTION:
        error = f"question must be 1 to {LONGEST_QUESTION} characters"
        return "invalid", respond(400, {"error": error})
    # The name someone signed in with. The rest of the ARN is the role, one for each agency.
    user = event["requestContext"]["identity"]["userArn"].split("/")[-1]
    wait = limits.seconds_to_wait(user)
    if wait:
        return "limited", respond(429, {"error": "too many questions"}, {"retry-after": str(wait)})

    with tracing.step("embed"):
        vector = models.embed([question], "query")[0]
    with tracing.step("search"):
        found = search.nearest(agency, vector, PASSAGES)
    result = ask(os.environ["PROMPT"], question, found)
    searched = list(dict.fromkeys(passage["page"] for passage in found))
    if not result["answered"]:
        outcome = "blocked" if result["problems"] else "declined"
        return outcome, respond(200, {"answered": False, "searched": searched})
    sources = [
        {"page": found[item["passage"] - 1]["page"], "quote": item["quote"]}
        for item in result["evidence"]
    ]
    body = {"answered": True, "answer": result["reply"], "sources": sources, "searched": searched}
    return "answered", respond(200, body)


def ask(version, question, found):
    """What the model said, whether it claimed an answer, and whether the answer stands.

    An answer that fails the grounding check does not stand.
    """
    deadline = time.monotonic() + MODEL_SECONDS
    message, schema = prompts.build(version, question, found)
    said = models.chat(prompts.SYSTEM, message, schema, deadline)
    if said is None:
        return {"claimed": False, "answered": False, "problems": ["reply was cut off"]}
    evidence = [said["source"]] if "source" in said else said.get("evidence", [])
    problems = []
    if said["is_answered"]:
        texts = [passage["text"] for passage in found]
        evidence, problems = grounding.check(question, said["reply"], evidence, texts)
        quoted = [found[item["passage"] - 1] for item in evidence]
        if not problems and not any(answers(question, p, deadline) for p in quoted):
            problems = ["the quoted passage is about something else"]
    return {
        "claimed": said["is_answered"],
        "answered": said["is_answered"] and not problems,
        "problems": problems,
        "reply": said["reply"],
        "evidence": evidence,
        "said": said,
    }


def answers(question, passage, deadline):
    """Ask the model again, now only whether this one passage answers the question.

    A quote can be real and still be about a similar program or form.
    """
    message, schema = prompts.build_check(question, passage)
    said = models.chat(prompts.CHECK_SYSTEM, message, schema, deadline)
    return said is not None and said["is_answer"]


def respond(status, body, headers=None):
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json"} | (headers or {}),
        "body": json.dumps(body),
    }
