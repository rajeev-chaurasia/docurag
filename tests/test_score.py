"""How the evaluation counts, on made-up replies."""

import run

QUESTIONS = [{"id": "open", "withheld": False}, {"id": "gone", "withheld": True}]


def row(name, supported, claimed, answered):
    return {
        "id": name,
        "supported": supported,
        "replies": {"v": {"claimed": claimed, "answered": answered}},
    }


def count(*rows):
    return list(run.score(QUESTIONS, rows, "v").values())


def test_an_answer_without_the_right_page_is_unsupported():
    assert count(row("gone", False, True, True)) == [1, 1, 0, 0]


def test_the_check_can_stop_an_unsupported_answer():
    assert count(row("gone", False, True, False)) == [1, 0, 0, 0]


def test_declining_is_not_an_answer():
    assert count(row("gone", False, False, False), row("open", True, False, False)) == [0, 0, 0, 0]


def test_an_answer_from_the_right_page_counts_as_answered():
    assert count(row("open", True, True, True)) == [0, 0, 1, 1]


def test_an_answer_when_search_missed_the_page_is_unsupported():
    assert count(row("open", False, True, True)) == [1, 1, 0, 0]


def test_the_gate_catches_either_kind_of_step_back():
    saved = {"v": {"unsupported_checked": 1, "answered_checked": 18}}
    assert run.worse(saved, saved) == []
    assert run.worse({"v": {"unsupported_checked": 2, "answered_checked": 18}}, saved)
    assert run.worse({"v": {"unsupported_checked": 1, "answered_checked": 17}}, saved)
