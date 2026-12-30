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

CHECK = (
    "In asks_about, name the exact program, form, fee or topic the question asks about. In "
    "reply_is_about, name the one the reply describes. Set same to true only if they are the "
    "same one, not just similar or related."
)
CHECK_FIELDS = {
    "asks_about": {"type": "string"},
    "reply_is_about": {"type": "string"},
    "same": {"type": "boolean"},
}


def build(version, question, found):
    instructions, fields = VERSIONS[version]
    return f"{shared(question, found)}\n\n{instructions}", schema(fields)


def build_check(question, reply, found):
    return f"{shared(question, found)}\n\nReply: {reply}\n\n{CHECK}", schema(CHECK_FIELDS)


def shared(question, found):
    """The start of every message. A model server can reuse its work on a repeated start."""
    listed = "\n\n".join(f"[{n}] {p['title']}\n{p['text']}" for n, p in enumerate(found, 1))
    return f"Passages:\n\n{listed}\n\nQuestion: {question}"


def schema(fields):
    return {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }
