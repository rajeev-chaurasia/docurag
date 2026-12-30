"""Who can ask about which agency, against the running stack."""

import pytest
import stack
from botocore.credentials import Credentials

QUESTION = "Do I need insurance to register my vehicle?"


def test_a_reader_gets_an_answer_quoted_from_its_own_agency():
    status, body, _ = stack.ask("dmv", QUESTION, stack.reader("dmv", "access-own"))
    assert status == 200, body
    assert body["answered"], body
    for source in body["sources"]:
        key = f"dmv/{source['page']}.txt"
        stack.client("s3").head_object(Bucket=stack.bucket(), Key=key)


@pytest.mark.parametrize("agency", ["ssa", "studentaid", "va"])
def test_a_reader_cannot_ask_about_another_agency(agency):
    status, body, _ = stack.ask(agency, QUESTION, stack.reader("dmv", "access-other"))
    assert status == 403, body


def test_an_unsigned_request_is_refused():
    assert stack.ask("dmv", QUESTION)[0] == 403


def test_a_made_up_key_is_refused():
    assert stack.ask("dmv", QUESTION, Credentials("AKIAMADEUPKEY0000000", "x" * 40))[0] == 403


@pytest.mark.parametrize("question", ["", "   ", "x" * 501, 7, None])
def test_a_bad_question_is_refused(question):
    status, body, _ = stack.ask("dmv", question, stack.reader("dmv", "access-bad"))
    assert (status, body) == (400, {"error": "question must be 1 to 500 characters"})


REFUSED = {
    "answer": ["s3:GetObject", "s3:PutObject", "es:ESHttpDelete", "dynamodb:Scan"],
    "ingest": ["s3:PutObject", "s3:DeleteObject", "bedrock:InvokeModel", "es:ESHttpDelete"],
}


@pytest.mark.parametrize("function", REFUSED)
def test_a_function_cannot_do_more_than_its_job(function):
    results = stack.client("iam").simulate_principal_policy(
        PolicySourceArn=f"arn:aws:iam::{stack.account()}:role/docurag-{function}",
        ActionNames=REFUSED[function],
    )["EvaluationResults"]
    decisions = {r["EvalActionName"]: r["EvalDecision"] for r in results}
    assert decisions == dict.fromkeys(REFUSED[function], "implicitDeny")
