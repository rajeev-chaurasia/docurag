"""X-Ray tracing: how long each step of an answer took."""

import os

from aws_xray_sdk.core import patch, xray_recorder
from aws_xray_sdk.core.context import Context
from aws_xray_sdk.core.models.trace_header import TraceHeader
from aws_xray_sdk.core.sampling.local.sampler import LocalSampler

# In Lambda the library expects the platform to open each function's segment. The
# emulator does not, so a plain context is used and the function opens its own.
# The evaluation runs the same code without a segment, which is not an error.
xray_recorder.configure(
    context=Context(context_missing="IGNORE_ERROR"),
    sampler=LocalSampler(),
    daemon_address=os.environ.get("XRAY_DAEMON"),
)
# Adds a timed entry to the trace for every AWS call.
patch(["botocore"])

step = xray_recorder.in_subsegment


def segment(name, header=None):
    """Open a segment, continuing the caller's trace when it sent a header."""
    caller = TraceHeader.from_header_str(header)
    return xray_recorder.in_segment(
        name, traceid=caller.root, parent_id=caller.parent, sampling=caller.sampled
    )
