import passages


def test_the_first_line_is_the_title():
    assert passages.split("Renew a license\n\nRenew online.\n") == (
        "Renew a license",
        ["Renew online."],
    )


def test_short_paragraphs_share_a_passage():
    assert passages.split("T\n\nOne.\n\nTwo.")[1] == ["One.\nTwo."]


def test_no_passage_is_too_long_and_no_words_are_lost():
    text = "\n\n".join(f"Paragraph {n}. " + "Some words here. " * (n % 90) for n in range(120))
    split = passages.split(f"T\n\n{text}")[1]
    assert max(map(len, split)) <= passages.LIMIT
    assert " ".join(split).split() == text.split()


def test_a_long_run_without_spaces_is_still_cut():
    assert [len(p) for p in passages.split("T\n\n" + "x" * 2500)[1]] == [1000, 1000, 500]


def test_an_empty_page_has_no_passages():
    assert passages.split("Title only\n")[1] == []
