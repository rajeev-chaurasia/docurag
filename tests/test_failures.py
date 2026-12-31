"""What a caller sees, and what is logged, when something the service needs is down."""

import json
import urllib.error

import pytest
import run  # noqa: F401  (points the clients at the emulator)
from botocore.exceptions import ReadTimeoutError

import answer

FOUND = [{"page": "fees", "title": "Fees", "text": "The fee is $20 for each search you make."}]
SAID = {
    "is_answered": True,
    "reply": "Each search costs $20.",
    "source": {"passage": 1, "quote": "The fee is $20 for each search"},
}
QUESTION = "What does a secret search cost?"


@pytest.fixture(autouse=True)
def working(monkeypatch):
    """A service where everything responds. Each test then breaks one part."""
    monkeypatch.setenv("PROMPT", "quote-after")
    monkeypatch.setattr(answer.limits, "seconds_to_wait", lambda user: 0)
    monkeypatch.setattr(answer.models, "embed", lambda texts, task: [[0.0]])
    monkeypatch.setattr(answer.search, "nearest", lambda agency, vector, count: FOUND)
    monkeypatch.setattr(answer.models, "chat", lambda *args: SAID | {"is_answer": True})


def ask():
    identity = {"userArn": "arn:aws:sts::1:assumed-role/reader/someone"}
    event = {
        "pathParameters": {"agency": "dmv"},
        "headers": {},
        "requestContext": {"identity": identity},
        "body": json.dumps({"question": QUESTION}),
    }
    response = answer.handler(event, None)
    return response["statusCode"], json.loads(response["body"]), response["headers"]


def fail(error):
    def call(*_args):
        raise error

    return call


def test_a_working_service_answers_with_its_source():
    status, body, _ = ask()
    source = {"page": "fees", "quote": "The fee is $20 for each search"}
    assert status == 200
    assert body == {
        "answered": True,
        "answer": "Each search costs $20.",
        "sources": [source],
        "searched": ["fees"],
    }


@pytest.mark.parametrize(
    ("part", "name", "error"),
    [
        ("models", "embed", urllib.error.URLError("refused")),
        ("models", "embed", TimeoutError()),
        ("search", "nearest", urllib.error.URLError("refused")),
        ("models", "chat", ReadTimeoutError(endpoint_url="model")),
    ],
)
def test_a_part_that_is_down_gives_a_clear_reply(monkeypatch, capsys, part, name, error):
    monkeypatch.setattr(getattr(answer, part), name, fail(error))
    status, body, headers = ask()
    assert (status, headers["retry-after"]) == (503, "5")
    assert body == {"error": "temporarily unavailable, try again"}
    assert '"outcome": "failed"' in capsys.readouterr().out


def test_a_bug_is_not_reported_as_an_outage(monkeypatch):
    monkeypatch.setattr(answer.search, "nearest", fail(KeyError("hits")))
    with pytest.raises(KeyError):
        ask()


@pytest.mark.parametrize(
    ("said", "outcome"),
    [
        (None, "blocked"),
        (SAID | {"reply": "Each search costs $75."}, "blocked"),
        (SAID | {"is_answer": False}, "blocked"),
        (SAID | {"is_answered": False, "reply": ""}, "declined"),
    ],
)
def test_an_answer_that_does_not_hold_up_is_not_given(monkeypatch, capsys, said, outcome):
    monkeypatch.setattr(answer.models, "chat", lambda *args: said)
    assert ask()[:2] == (200, {"answered": False, "searched": ["fees"]})
    assert f'"outcome": "{outcome}"' in capsys.readouterr().out


def test_every_model_call_for_a_question_shares_one_deadline(monkeypatch):
    quotes = [SAID["source"], {"passage": 1, "quote": "for each search you make"}]
    said = {"is_answered": True, "reply": "Each search costs $20.", "evidence": quotes}
    deadlines = []

    def chat(*args):
        deadlines.append(args[-1])
        return said | {"is_answer": False}

    monkeypatch.setattr(answer.models, "chat", chat)
    ask()
    assert len(deadlines) == 3
    assert len(set(deadlines)) == 1


def test_the_log_never_has_the_question_or_the_user(capsys):
    ask()
    logged = capsys.readouterr().out
    assert "outcome" in logged
    assert "secret" not in logged and "someone" not in logged


def test_limits_count_the_user_first_and_then_everyone(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setenv("QUESTIONS_PER_MINUTE", "2")
    monkeypatch.setenv("QUESTIONS_PER_DAY", "3")
    monkeypatch.setattr(answer.limits.time, "time", lambda: 86_400 * 100 + 70)
    asked = {}

    def update_item(Key, ExpressionAttributeValues, **_kwargs):
        key = Key["user"]["S"], Key["minute"]["N"]
        if asked.get(key, 0) >= int(ExpressionAttributeValues[":limit"]["N"]):
            refused = answer.limits.dynamodb.exceptions.ConditionalCheckFailedException
            raise refused({"Error": {}}, "UpdateItem")
        asked[key] = asked.get(key, 0) + 1

    monkeypatch.setattr(answer.limits.dynamodb, "update_item", update_item)
    waits = [answer.limits.seconds_to_wait(user) for user in ("a", "a", "a", "b", "b")]
    assert waits == [0, 0, 50, 0, 86_330]
