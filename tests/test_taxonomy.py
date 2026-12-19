from agentgate.taxonomy import BLOCKING, CATEGORIES, Category, describe


def test_every_category_has_a_spec():
    for category in Category:
        assert category in CATEGORIES


def test_severities_are_block_or_warn():
    assert {spec.severity for spec in CATEGORIES.values()} == {"block", "warn"}


def test_blocking_set_matches_severities():
    assert BLOCKING == {c for c, s in CATEGORIES.items() if s.severity == "block"}


def test_every_category_asks_a_question():
    for spec in CATEGORIES.values():
        assert spec.question.endswith("?")
        assert spec.why


def test_describe_is_readable():
    assert describe(Category.SHAPE).startswith("shape (block): ")
