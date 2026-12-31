"""Bob's metrics and zones (A10)."""

from archkeep.model.metrics import metrics


def test_a_stable_concrete_package_is_in_the_zone_of_pain():
    m = metrics(ca=5, ce=0, abstractions=0, definitions=4)

    assert (m.instability, m.abstractness, m.distance, m.zone) == (0.0, 0.0, 1.0, "pain")


def test_an_unstable_abstract_package_is_useless():
    assert metrics(ca=0, ce=3, abstractions=2, definitions=2).zone == "useless"


def test_close_to_the_main_sequence_is_healthy_within_the_threshold():
    assert metrics(ca=1, ce=3, abstractions=0, definitions=3).zone == "main_sequence"  # D = 0.25
    assert metrics(ca=1, ce=3, abstractions=0, definitions=3, threshold=0.2).zone == "pain"


def test_a_package_with_no_dependencies_is_isolated():
    m = metrics(ca=0, ce=0, abstractions=0, definitions=1)

    assert (m.instability, m.distance, m.zone) == (None, None, "isolated")


def test_abstractness_is_the_share_of_definitions_that_are_abstract():
    assert metrics(ca=1, ce=1, abstractions=1, definitions=4).abstractness == 0.25


def test_nothing_to_count_has_no_abstractness_and_no_zone():
    """Only data, exceptions, constants or re-exports (ADR 0048)."""
    m = metrics(ca=6, ce=0, abstractions=0, definitions=0)

    assert (m.instability, m.abstractness, m.distance, m.zone) == (0.0, None, None, "unmeasured")


def test_no_dependencies_says_more_than_nothing_to_count():
    m = metrics(ca=0, ce=0, abstractions=0, definitions=0)

    assert (m.instability, m.abstractness, m.zone) == (None, None, "isolated")
