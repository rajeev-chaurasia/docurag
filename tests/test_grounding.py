import grounding

TEXTS = [
    "The fee is $1,250.50 . You must pay within 30 days.",
    "If you re late , you can’t renew online.",
]
PAY = {"passage": 1, "quote": "You must pay within 30 days"}
MISSING = ["no quote found in the passages"]


def check(reply, *evidence, question="What do I pay?"):
    return grounding.check(question, reply, list(evidence), TEXTS)


def test_a_quoted_answer_passes():
    assert check("Pay $1250.50 within 30 days.", PAY) == ([PAY], [])


def test_spacing_case_and_apostrophes_do_not_matter():
    quote = {"passage": 2, "quote": "if you're late, you can't renew  online"}
    assert check("No.", quote) == ([quote], [])


def test_an_answer_without_a_quote_fails():
    assert check("Pay soon.") == ([], MISSING)


def test_a_changed_quote_fails():
    assert check("Pay soon.", PAY | {"quote": "You must pay within 60 days"}) == ([], MISSING)


def test_a_quote_credited_to_the_wrong_passage_fails():
    assert check("Pay soon.", PAY | {"passage": 2}) == ([], MISSING)


def test_a_passage_that_does_not_exist_fails():
    assert check("Pay soon.", PAY | {"passage": 3}) == ([], MISSING)
    assert check("Pay soon.", PAY | {"passage": 0}) == ([], MISSING)


def test_a_quote_too_short_to_mean_anything_fails():
    assert check("Yes.", {"passage": 1, "quote": "the fee"}) == ([], MISSING)


def test_a_bad_quote_is_dropped_and_a_good_one_kept():
    assert check("Pay within 30 days.", PAY | {"passage": 2}, PAY) == ([PAY], [])


def test_a_number_the_quoted_passages_do_not_have_fails():
    expected = ["numbers not in the quoted passages: 75"]
    assert check("Pay $75 within 30 days.", PAY) == ([PAY], expected)


def test_a_number_from_a_passage_that_is_not_quoted_fails():
    late = {"passage": 2, "quote": "you can't renew online"}
    assert check("Pay in 30 days.", late)[1] == ["numbers not in the quoted passages: 30"]


def test_a_number_from_the_question_is_allowed():
    assert check("Yes, the 9/11 fee.", PAY, question="Is there a 9/11 fee?") == ([PAY], [])
