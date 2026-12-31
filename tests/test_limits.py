"""The per-user limit, against the running stack."""

import time
from concurrent.futures import ThreadPoolExecutor

import stack

LIMIT = 10
QUESTION = "Can I transfer my Post-9/11 GI Bill benefits?"


def test_one_user_is_limited_and_another_is_not():
    # Start early in a minute so that every request counts against the same one.
    if time.time() % 60 > 15:
        time.sleep(60 - time.time() % 60)
    minute = int(time.time()) // 60
    user = f"limits-{minute}"
    # Leave room for two, so the test waits for two answers instead of ten.
    stack.client("dynamodb").put_item(
        TableName="docurag-limits",
        Item={
            "user": {"S": user},
            "minute": {"N": str(minute)},
            "asked": {"N": str(LIMIT - 2)},
        },
    )
    credentials = stack.reader("va", user)
    with ThreadPoolExecutor(6) as pool:
        replies = list(pool.map(lambda _: stack.ask("va", QUESTION, credentials), range(6)))
    assert sorted(status for status, _, _ in replies) == [200] * 2 + [429] * 4
    for status, body, headers in replies:
        if status == 429:
            assert body == {"error": "too many questions"}
            assert 1 <= int(headers["retry-after"]) <= 60

    # Asking about another agency does not get around it.
    assert stack.ask("ssa", QUESTION, stack.reader("ssa", user))[0] == 429
    assert stack.ask("va", QUESTION, stack.reader("va", f"{user}-other"))[0] == 200
