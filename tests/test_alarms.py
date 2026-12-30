"""Break the running stack and check that someone would be told."""

import json
import time

import pytest
import stack

FUNCTION = "docurag-answer"


def set_embed_url(url):
    client = stack.client("lambda")
    settings = client.get_function_configuration(FunctionName=FUNCTION)["Environment"]["Variables"]
    before = settings["EMBED_URL"]
    client.update_function_configuration(
        FunctionName=FUNCTION, Environment={"Variables": settings | {"EMBED_URL": url}}
    )
    client.get_waiter("function_updated_v2").wait(FunctionName=FUNCTION)
    return before


def quiet(alarm):
    found = stack.client("cloudwatch").describe_alarms(AlarmNames=[alarm])["MetricAlarms"]
    return found[0]["StateValue"] != "ALARM"


@pytest.fixture
def inbox():
    """A queue that hears what the alarms topic says."""
    sqs, sns = stack.client("sqs"), stack.client("sns")
    name = f"docurag-alarm-test-{int(time.time())}"
    url = sqs.create_queue(QueueName=name)["QueueUrl"]
    arn = f"arn:aws:sqs:{stack.REGION}:000000000000:{name}"
    topic = f"arn:aws:sns:{stack.REGION}:000000000000:docurag-alarms"
    subscription = sns.subscribe(TopicArn=topic, Protocol="sqs", Endpoint=arn)["SubscriptionArn"]
    heard = []

    def said(alarm, state):
        got = sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=10).get("Messages", [])
        for message in got:
            notice = json.loads(json.loads(message["Body"])["Message"])
            heard.append((notice["AlarmName"], notice["NewStateValue"]))
            sqs.delete_message(QueueUrl=url, ReceiptHandle=message["ReceiptHandle"])
        return (alarm, state) in heard

    yield said
    sns.unsubscribe(SubscriptionArn=subscription)
    sqs.delete_queue(QueueUrl=url)


def test_an_outage_is_reported_and_so_is_its_end(inbox):
    # An alarm that is already on, after a load test for example, says nothing new.
    stack.until(lambda: quiet("docurag-failed-answers"), seconds=240)
    # Nothing listens on this port, so the model that makes the vectors is out of reach.
    before = set_embed_url("http://host.docker.internal:9")
    try:
        reader = stack.reader("dmv", f"alarm-{int(time.time())}")
        replies = [stack.ask("dmv", "Do I need insurance?", reader) for _ in range(4)]
        assert [status for status, _, _ in replies] == [503] * 4
        stack.until(lambda: inbox("docurag-failed-answers", "ALARM"), seconds=150)
    finally:
        set_embed_url(before)
    stack.until(lambda: inbox("docurag-failed-answers", "OK"), seconds=240)
    assert stack.ask("dmv", "Do I need insurance to register my vehicle?", reader)[0] == 200


def test_a_page_that_cannot_be_indexed_is_reported(inbox):
    """The fourth delivery goes to the dead-letter queue, which the alarm watches."""
    url = stack.client("sqs").get_queue_url(QueueName="docurag-ingest-dead")["QueueUrl"]
    stack.client("sqs").send_message(QueueUrl=url, MessageBody="{}")
    try:
        stack.until(lambda: inbox("docurag-ingest-dead-letters", "ALARM"), seconds=150)
    finally:
        stack.client("sqs").purge_queue(QueueUrl=url)
