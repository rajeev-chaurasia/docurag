"""Check a reply against the passages the model was given, without asking a model."""

import re

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def letters(text):
    """Only letters and digits. The pages have stray spaces and lost apostrophes."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def numbers(text):
    return {n.replace(",", "") for n in NUMBER.findall(text)}


def check(question, reply, evidence, texts):
    """The quotes that hold up, and why the reply cannot be trusted, if it cannot.

    A quote must appear in the passage it names. At least one must, and every number in
    the reply must appear in the question or in a passage quoted correctly.
    """
    good = []
    for item in evidence:
        number, quote = item["passage"], item["quote"]
        if (
            1 <= number <= len(texts)
            and len(quote.split()) >= 3
            and letters(quote) in letters(texts[number - 1])
        ):
            good.append(item)
    if not good:
        return [], ["no quote found in the passages"]
    quoted = " ".join(texts[item["passage"] - 1] for item in good)
    unknown = numbers(reply) - numbers(question) - numbers(quoted)
    if unknown:
        return good, [f"numbers not in the quoted passages: {', '.join(sorted(unknown))}"]
    return good, []
