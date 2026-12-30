"""The prompt versions that were compared, and the one the service uses."""

# A model fills these in from first to last, so their order matters.
# Some model servers sort fields by name, and these names sort into the same order.
ANSWERED = {"is_answered": {"type": "boolean"}, "reply": {"type": "string"}}
QUOTE = {
    "type": "object",
    "properties": {"passage": {"type": "integer"}, "quote": {"type": "string"}},
    "required": ["passage", "quote"],
    "additionalProperties": False,
}
DECLINE = "If the passages do not answer it, set is_answered to false and leave reply empty."
SHORT = "Answer the question in one to three sentences"

# Each version is what the model is told after the passages and question, and what it fills in.
VERSIONS = {
    "plain": (f"{SHORT}.", ANSWERED),
    "passages-only": (f"{SHORT}, using only the passages.", ANSWERED),
    "may-decline": (f"{SHORT}, using only the passages. {DECLINE}", ANSWERED),
    "quote-first": (
        f"{SHORT}, using only the passages. First copy the sentences that answer it into "
        "evidence, word for word, each with its passage number. If no sentence answers it, "
        f"leave evidence empty. {DECLINE}",
        {"evidence": {"type": "array", "items": QUOTE}} | ANSWERED,
    ),
    "quote-after": (
        f"{SHORT}, using only the passages. {DECLINE} Then copy the one sentence the reply "
        "depends on most into source, word for word, with its passage number.",
        ANSWERED | {"source": QUOTE},
    ),
}

SYSTEM = "You answer questions from the public about government services."

CHECK_SYSTEM = "You check whether a passage answers a question."
CHECK = (
    "In asks_for, write what the question wants to know. In gives, write what the passage says "
    "about exactly that, or nothing. Set is_answer to true only if the passage answers the "
    "question that was asked. A passage about a different plan, form, card or step is not an "
    "answer."
)
CHECK_FIELDS = {
    "asks_for": {"type": "string"},
    "gives": {"type": "string"},
    "is_answer": {"type": "boolean"},
}


def build(version, question, found):
    """The message and reply schema. The passages come first so versions share a start."""
    instructions, fields = VERSIONS[version]
    listed = "\n\n".join(f"[{n}] {show(passage)}" for n, passage in enumerate(found, 1))
    message = f"Passages:\n\n{listed}\n\nQuestion: {question}\n\n{instructions}"
    return message, schema(fields)


def build_check(question, passage):
    message = f"Passage: {show(passage)}\n\nQuestion: {question}\n\n{CHECK}"
    return message, schema(CHECK_FIELDS)


def show(passage):
    return f"{passage['title']}\n{passage['text']}"


def schema(fields):
    return {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }
