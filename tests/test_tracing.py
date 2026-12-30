"""One request leaves one trace that shows how long each step took."""

import datetime
import json
import time

import stack

STEPS = {"dynamodb", "embed", "search", "bedrock-runtime"}


def names(document):
    return {document["name"]}.union(*(names(part) for part in document.get("subsegments", [])))


def test_a_trace_shows_every_step():
    xray = stack.client("xray")
    # The sampler always keeps the first request in a second.
    time.sleep(1.1)
    start = datetime.datetime.now(datetime.UTC)
    reader = stack.reader("dmv", f"trace-{int(time.time())}")
    assert stack.ask("dmv", "Do I need insurance to register my vehicle?", reader)[0] == 200

    def complete():
        now = datetime.datetime.now(datetime.UTC)
        found = xray.get_trace_summaries(StartTime=start, EndTime=now)["TraceSummaries"]
        for trace in xray.batch_get_traces(TraceIds=[t["Id"] for t in found[:5]])["Traces"]:
            parts = [names(json.loads(s["Document"])) for s in trace["Segments"]]
            if STEPS | {"docurag-answer"} <= set().union(*parts):
                return True
        return False

    stack.until(complete, seconds=30)
