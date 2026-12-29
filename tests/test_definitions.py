"""Which definitions count towards abstractness, whatever the language (A9, ADR 0048)."""

from archview.extract.definitions import Counts, Definition, Known, Names, count
from archview.model.graph import Import

KNOWN = Known(errors=frozenset({"StopIteration"}), data=frozenset({"BaseModel"}))


def names(*definitions: Definition, **imported: tuple[str, int]) -> Names:
    return Names(definitions, {local: (origin,) for local, origin in imported.items()})


def imports(*found: tuple[str, int, str]) -> list[Import]:
    return [Import(importer, imported, "", line, "") for importer, line, imported in found]


def counted(*definitions: Definition, known: Known = KNOWN) -> tuple[int, int]:
    """How many of one file's definitions are abstract, and how many count."""
    found = count({"m": names(*definitions)}, [], known)["m"]
    return found.abstractions, found.definitions


def test_an_exception_does_not_count_next_to_the_interface_that_raises_it():
    port = Definition("PaymentGateway", abstract=True, behaves=True)

    assert counted(port, Definition("Declined", bases=("Exception",))) == (1, 1)


def test_an_outside_base_named_like_an_error_makes_an_exception():
    for base in ("StopIteration", "HTTPError", "click.ClickException"):
        assert counted(Definition("Stop", bases=(base,), behaves=True)) == (0, 0), base


def test_a_class_is_no_exception_for_its_own_name():
    assert counted(Definition("ValidationError")) == (0, 1)


def test_data_does_not_count_unless_it_does_something():
    assert counted(Definition("Order", data=True)) == (0, 0)
    assert counted(Definition("Out", bases=("BaseModel",))) == (0, 0)
    assert counted(Definition("Cart", data=True, behaves=True)) == (0, 1)
    assert counted(Definition("Cart", bases=("BaseModel",), behaves=True)) == (0, 1)


def test_an_abstract_class_with_a_data_base_is_still_an_abstraction():
    assert counted(Definition("Shape", abstract=True, bases=("BaseModel",))) == (1, 1)


def test_a_private_definition_does_not_count_but_says_what_its_children_are():
    base = Definition("_Base", public=False, bases=("BaseModel",))

    assert counted(base, Definition("Out", bases=("_Base",))) == (0, 0)


def test_data_that_inherits_a_method_counts():
    cart = Definition("Cart", data=True, behaves=True)

    assert counted(cart, Definition("Basket", data=True, bases=("Cart",))) == (0, 2)


def test_an_unknown_outside_base_is_a_method_only_where_the_language_says_so():
    interface = Definition("Props", abstract=True, data=True, bases=("ViewProps",))

    assert counted(interface) == (0, 0)
    assert counted(interface, known=Known(unknown_behaves=True)) == (1, 1)


def test_a_name_counts_once_and_only_for_the_versions_that_count():
    interface = Definition("Port", abstract=True)

    assert counted(interface, interface) == (1, 1)
    assert counted(interface, Definition("Port")) == (0, 1)
    assert counted(interface, Definition("Port", data=True)) == (1, 1)
    assert counted(Definition("Port", data=True), Definition("Port", data=True)) == (0, 0)


def test_a_base_is_followed_to_the_file_that_defines_it():
    files = {
        "app.user": names(Definition("User", bases=("Base",)), Base=("Model", 1)),
        "app.models": names(Definition("Model", bases=("BaseModel",))),
        "other": names(Definition("Base"), Definition("Model")),
    }

    found = count(files, imports(("app.user", 1, "app.models")), KNOWN)

    assert found == {"app.user": Counts(0, 0), "app.models": Counts(0, 0), "other": Counts(2, 0)}


def test_a_base_is_followed_through_reexports_by_name_and_by_star():
    files = {
        "app.a": names(Definition("A", bases=("Base",)), Base=("Base", 1)),
        "app.b": names(Definition("B", bases=("models.Base",)), models=("models", 1)),
        "app.models": names(Base=("Base", 3)),
        "app.models.all": names(**{"*": ("*", 4)}),
        "app.models.base": names(Definition("Base", data=True)),
    }
    lines = imports(
        ("app.a", 1, "app.models"),
        ("app.b", 1, "app.models"),
        ("app.models", 3, "app.models.all"),
        ("app.models.all", 4, "app.models.base"),
    )

    found = count(files, lines, KNOWN)

    # Neither A nor B says it is data; only what they inherit does.
    assert (found["app.a"], found["app.b"]) == (Counts(0, 0), Counts(0, 0))


def test_a_renamed_outside_base_goes_by_its_own_name():
    files = {"m": names(Definition("Out", bases=("BM",)), BM=("BaseModel", 1))}

    assert count(files, imports(("m", 1, "pydantic")), KNOWN)["m"] == Counts(0, 0)


def test_a_class_that_is_its_own_base_and_a_ring_of_reexports_come_to_an_end():
    files = {
        "m": names(
            Definition("Order", bases=("Order",)),
            Definition("X", bases=("Lost",)),
            Lost=("Lost", 1),
        ),
        "n": names(Lost=("Lost", 1)),
    }

    found = count(files, imports(("m", 1, "n"), ("n", 1, "m")), KNOWN)

    assert found["m"] == Counts(2, 0)
