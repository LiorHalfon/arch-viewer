"""Plans: the components and imports an agent means to add or remove, drawn and
checked before the code exists (requirement V24, ADR 0025)."""

import json
import os
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from archview.cli import _with_default_command, build_parser, main
from archview.model.plan import PlanError, apply_plan, load_plan, parse_plan, plan_from_data
from archview.project import open_project
from archview.server.app import create_app
from archview.server.state import LINK_PLANS, NotFound, ViewerState
from tests.builders import model
from tests.typescript_support import TS_SAMPLE, requires_typescript

ROOT = Path(__file__).parent.parent
SHOP = ROOT / "examples" / "shop"
EXAMPLE = SHOP / "plan.example.toml"
WORKSPACE = Path(__file__).parent / "fixtures" / "workspace"
GOLDEN = Path(__file__).parent / "golden"
CHECKOUT = "shop.orders.checkout"


def golden(name: str, actual: str) -> None:
    path = GOLDEN / name
    if os.environ.get("UPDATE_GOLDEN"):
        path.write_text(actual)
    assert path.exists(), f"{name} is missing; run UPDATE_GOLDEN=1 uv run pytest"
    assert actual == path.read_text(), f"{name} changed; UPDATE_GOLDEN=1 to accept"


@pytest.fixture(scope="module")
def shop():
    return open_project(SHOP)


def plan_file(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "plan-feature.toml"
    path.write_text(text)
    return path


def applied(shop, text: str):
    return apply_plan(shop.model, parse_plan(text, "plan.toml"))


# ---------- reading ----------


def test_the_example_plan_reads_with_the_line_of_each_entry():
    plan = load_plan(EXAMPLE)
    assert [(c.id, c.line) for c in plan.components] == [(f"{CHECKOUT}.loyalty", 8)]
    assert [(i.source, i.target, i.line) for i in plan.imports] == [
        (f"{CHECKOUT}.loyalty", f"{CHECKOUT}.payment", 12),
        (f"{CHECKOUT}.receipt", f"{CHECKOUT}.loyalty", 16),
    ]
    assert [(r.source, r.target, r.line) for r in plan.removes] == [
        (f"{CHECKOUT}.receipt", f"{CHECKOUT}.cart", 20)
    ]
    assert plan.components[0].note == "points earned on the paid order, printed on the receipt"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (
            '[[components]]\nid = "a"\n',
            r"unknown table \[\[components\]\]; did you mean 'component'\?",
        ),
        (
            '[[import]]\nform = "a"\nto = "b"\n',
            r"plan.toml:1: \[\[import\]\] has no key 'form'; did you mean 'from'\?",
        ),
        ('[[import]]\nfrom = "a"\n', r"plan.toml:1: \[\[import\]\] needs 'to'"),
        ("[[component]]\nid = 3\n", r"id must be a non-empty string"),
        ('[[component]]\nid = "  "\n', r"id must be a non-empty string"),
        ('[[remove]]\nfrom = "a"\nto = "b"\nwhy = "x"\n', r"has no key 'why'"),
        ("[[component]\n", r"not valid TOML"),
        ('component = "a"\n', r"must be a list of \[\[component\]\] tables"),
    ],
)
def test_a_plan_that_cannot_be_read_says_why_and_where(text, message):
    with pytest.raises(PlanError, match=message):
        parse_plan(text, "plan.toml")


def test_a_missing_plan_file_is_a_plan_error(tmp_path):
    with pytest.raises(PlanError, match="cannot read the plan"):
        load_plan(tmp_path / "nope.toml")


# ---------- applying ----------


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (
            '[[component]]\nid = "loyalty"\n',
            r"not below shop; give its full id, such as shop.loyalty",
        ),
        (
            '[[component]]\nid = "shop.warehouse.loyalty"\n',
            r"goes in shop.warehouse, which is neither in the code",
        ),
        (
            f'[[component]]\nid = "{CHECKOUT}.payment.retry"\n',
            r"goes in shop.orders.checkout.payment, which is a module",
        ),
        (
            '[[component]]\nid = "shop.x"\n[[component]]\nid = "shop.x"\n',
            r"plan.toml:3: component shop.x is listed twice",
        ),
        (
            '[[import]]\nfrom = "shop.nope"\nto = "shop.orders"\n',
            r"from = 'shop.nope' is neither a module or package",
        ),
        (
            '[[import]]\nfrom = "shop.orders"\nto = "shop.nope"\n',
            r"to = 'shop.nope' is neither",
        ),
        (
            '[[import]]\nfrom = "shop.orders"\nto = "shop.orders"\n',
            r"shop.orders cannot import itself",
        ),
        (
            '[[import]]\nfrom = "shop.orders"\nto = "shop.api"\n' * 2,
            r"shop.orders -> shop.api is listed twice",
        ),
        (
            '[[remove]]\nfrom = "shop.orders"\nto = "shop.api"\n',
            r"the code has no import from shop.orders to shop.api to remove",
        ),
        (
            '[[component]]\nid = "shop.x"\n[[remove]]\nfrom = "shop.x"\nto = "shop.orders"\n',
            r"\[\[remove\]\] from = 'shop.x' is only in the plan",
        ),
        ('[[import]]\nfrom = "requests"\nto = "shop.orders"\n', r"from = 'requests' is neither"),
    ],
)
def test_every_name_in_a_plan_must_be_in_the_code_or_the_plan(shop, text, message):
    with pytest.raises(PlanError, match=message):
        applied(shop, text)


def test_a_plan_adds_its_components_and_imports_and_takes_out_its_removals(shop):
    result = apply_plan(shop.model, load_plan(EXAMPLE))
    loyalty = next(n for n in result.model.nodes if n.id == f"{CHECKOUT}.loyalty")
    assert (loyalty.kind, loyalty.parent) == ("module", CHECKOUT)
    assert loyalty.file == "shop/orders/checkout/loyalty.py"  # where it will be
    pairs = {(i.importer, i.imported) for i in result.model.imports}
    assert (f"{CHECKOUT}.receipt", f"{CHECKOUT}.loyalty") in pairs
    assert (f"{CHECKOUT}.receipt", f"{CHECKOUT}.cart") not in pairs
    assert [(i.importer, i.imported) for i in result.removed] == [
        (f"{CHECKOUT}.receipt", f"{CHECKOUT}.cart")
    ]
    assert result.added == {f"{CHECKOUT}.loyalty"}
    assert len(shop.model.nodes) + 1 == len(result.model.nodes)


def test_what_the_code_already_has_counts_as_built(shop):
    result = applied(
        shop,
        f'[[component]]\nid = "{CHECKOUT}.payment"\n'
        f'[[import]]\nfrom = "{CHECKOUT}"\nto = "shop.orders.catalog"\n',
    )
    assert result.added == frozenset()
    assert result.new_imports == ()
    assert result.not_built() == {
        "plan": "plan.toml",
        "components": [],
        "imports": [],
        "removes": [],
    }
    assert result.model == shop.model


def test_a_planned_package_holds_the_planned_modules_below_it(shop):
    result = applied(
        shop,
        '[[component]]\nid = "shop.returns"\n[[component]]\nid = "shop.returns.refund"\n'
        '[[import]]\nfrom = "shop.returns.refund"\nto = "shop.orders"\n',
    )
    nodes = {n.id: n for n in result.model.nodes}
    assert (nodes["shop.returns"].kind, nodes["shop.returns"].file) == (
        "package",
        "shop/returns/__init__.py",
    )
    assert nodes["shop.returns.refund"].file == "shop/returns/refund.py"


@requires_typescript
def test_a_planned_typescript_file_sits_under_the_same_source_root():
    model = open_project(TS_SAMPLE).model
    result = apply_plan(model, parse_plan('[[component]]\nid = "ts-sample/app/Cart.tsx"\n', "p"))
    cart = next(n for n in result.model.nodes if n.id == "ts-sample/app/Cart.tsx")
    assert cart.file == "app/Cart.tsx"


# ---------- archview check --plan ----------


def run(capsys, *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_check_with_a_plan_says_whether_the_plan_breaks_a_rule(capsys, monkeypatch):
    monkeypatch.chdir(ROOT)
    code, out, _ = run(
        capsys, "check", "examples/shop", "--plan", "examples/shop/plan.example.toml"
    )
    assert code == 1
    golden("shop-plan-check.txt", out)
    assert "VIOLATION receipt -> loyalty" in out
    assert "UNDECLARED loyalty" in out
    assert "receipt -> cart" not in out.split("planned, not built")[0]  # the plan removes it


def test_check_with_a_plan_lists_what_is_not_built_in_json(capsys, tmp_path):
    plan = plan_file(tmp_path, '[[import]]\nfrom = "shop.api"\nto = "shop.orders"\n')
    code, out, _ = run(capsys, "check", str(SHOP), "--plan", str(plan), "--format", "json")
    report = json.loads(out)
    assert code == 1  # the shop's own planted problems
    assert report["planned_not_built"] == {
        "plan": str(plan),
        "components": [],
        "imports": [],  # the API already imports the business rules: built
        "removes": [],
    }


def test_check_without_a_plan_has_no_plan_section(capsys):
    _, out, _ = run(capsys, "check", str(SHOP), "--format", "json")
    assert "planned_not_built" not in json.loads(out)


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (["--update-baseline"], "--plan does not work with --update-baseline"),
        (["--stop-hook"], "--plan does not work with --stop-hook"),
    ],
)
def test_check_refuses_a_plan_where_it_means_nothing(capsys, extra, message):
    code, _, err = run(capsys, "check", str(SHOP), "--plan", str(EXAMPLE), *extra)
    assert code == 2
    assert message in err


def test_check_with_a_broken_plan_could_not_run(capsys, tmp_path):
    plan = plan_file(tmp_path, '[[import]]\nfrom = "shop.orders"\nto = "shop.nope"\n')
    code, _, err = run(capsys, "check", str(SHOP), "--plan", str(plan))
    assert code == 2
    assert f"plan {plan}:1:" in err and "shop.nope" in err


def test_the_viewer_takes_a_plan_with_or_without_the_serve_command():
    for argv in (["serve", ".", "--plan", "/tmp/p.toml"], [".", "--plan", "/tmp/p.toml"]):
        args = build_parser().parse_args(_with_default_command(argv))
        assert (args.command, args.plan) == ("serve", Path("/tmp/p.toml"))


# ---------- the viewer ----------


@pytest.fixture
def shop_copy(tmp_path):
    repo = tmp_path / "shop"
    shutil.copytree(SHOP, repo)
    return repo


def test_two_servers_on_one_repo_never_see_each_others_plan(shop_copy, tmp_path):
    planned = ViewerState(shop_copy, plan_path=EXAMPLE)
    plain = ViewerState(shop_copy)
    ids = lambda state: {n["id"] for n in state.view(root=CHECKOUT)["nodes"]}  # noqa: E731
    assert f"{CHECKOUT}.loyalty" in ids(planned)
    assert f"{CHECKOUT}.loyalty" not in ids(plain)
    assert "plan" in planned.summary() and "plan" not in plain.summary()
    assert plain.check()["ok"] is False and "planned_not_built" not in plain.check()
    # the plan stays in memory: nothing was written next to the repo or into it
    assert sorted(p.name for p in tmp_path.iterdir()) == ["shop"]
    assert not any("plan" in p.name for p in shop_copy.rglob("*") if p.name != "plan.example.toml")


def test_a_plan_from_the_link_stays_with_the_request_that_sent_it(shop_copy):
    one, two = ViewerState(shop_copy), ViewerState(shop_copy)
    link = json.dumps({"component": [{"id": f"{CHECKOUT}.loyalty"}]})
    ids = lambda view: {n["id"] for n in view["nodes"]}  # noqa: E731
    assert f"{CHECKOUT}.loyalty" in ids(one.view(root=CHECKOUT, plan=link))
    assert f"{CHECKOUT}.loyalty" not in ids(one.view(root=CHECKOUT))
    assert f"{CHECKOUT}.loyalty" not in ids(two.view(root=CHECKOUT))
    assert "plan" not in one.summary()


def test_a_link_plan_adds_to_the_plan_file(shop_copy):
    state = ViewerState(shop_copy, plan_path=EXAMPLE)
    link = json.dumps({"import": [{"from": f"{CHECKOUT}.loyalty", "to": f"{CHECKOUT}.tax"}]})
    edges = {(e["source"], e["target"]) for e in state.view(root=CHECKOUT, plan=link)["edges"]}
    assert (f"{CHECKOUT}.loyalty", f"{CHECKOUT}.tax") in edges
    assert (f"{CHECKOUT}.loyalty", f"{CHECKOUT}.payment") in edges


def test_the_view_marks_what_the_plan_adds_and_removes(shop_copy, monkeypatch):
    monkeypatch.chdir(ROOT)
    state = ViewerState(shop_copy, plan_path=Path("examples/shop/plan.example.toml"))
    view = state.view(root=CHECKOUT)
    golden("shop-plan-view.json", json.dumps(view, indent=2) + "\n")
    nodes = {n["id"]: n for n in view["nodes"]}
    assert nodes[f"{CHECKOUT}.loyalty"]["planned"] is True
    assert (
        nodes[f"{CHECKOUT}.loyalty"]["note"]
        == "points earned on the paid order, printed on the receipt"
    )
    assert "planned" not in nodes[f"{CHECKOUT}.payment"]
    edges = {
        (e["source"].rsplit(".", 1)[1], e["target"].rsplit(".", 1)[1]): e for e in view["edges"]
    }
    assert edges["receipt", "loyalty"]["planned"] and edges["receipt", "loyalty"]["violation"]
    assert edges["receipt", "cart"]["removing"] and not edges["receipt", "cart"]["violation"]
    assert "planned" not in edges["payment", "tax"] and "removing" not in edges["payment", "tax"]
    assert 'class="module planned"' in view["dot"]  # nothing in it to measure yet
    assert "removing" not in view["dot"] and "violation" not in view["dot"]
    export = state.export(CHECKOUT, "dot", False, False)
    assert 'class="module planned"' in export
    assert 'constraint=false class="removing"' in export
    assert 'class="violation planned"' in export


@pytest.fixture
def two_packages(tmp_path):
    """`app`, whose package `a` imports its package `b`."""
    files = {"a/__init__.py": "", "b/__init__.py": "", "b/y.py": "", "__init__.py": ""}
    for name, text in {**files, "a/x.py": "from app.b import y\n"}.items():
        path = tmp_path / "app" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return tmp_path


@pytest.mark.parametrize("hide_tests", [False, True])
@pytest.mark.parametrize("from_link", [False, True])
def test_a_planned_import_that_closes_a_loop_is_the_line_against(
    two_packages, from_link, hide_tests
):
    # Without the plan's word for it the two lines tie, and `a -> b` is the one to go up.
    (two_packages / "app" / "a" / "test_x.py").write_text("from app.a import x\n")
    path = plan_file(two_packages, '[[import]]\nfrom = "app.b.y"\nto = "app.a.x"\n')
    link = json.dumps({"import": [{"from": "app.b.y", "to": "app.a.x"}]})
    state = ViewerState(two_packages, plan_path=None if from_link else path)

    view = state.view(hide_tests=hide_tests, plan=link if from_link else None)

    assert [(e["source"], e["against"], e["main"]) for e in view["edges"]] == [
        ("app.a", False, True),
        ("app.b", True, False),
    ]
    assert {n["id"]: n["layer"] for n in view["nodes"]} == {"app.a": 0, "app.b": 1}


def test_a_line_the_plan_removes_is_no_part_of_the_order(two_packages):
    plan = json.dumps({"remove": [{"from": "app.a", "to": "app.b"}]})

    [edge] = ViewerState(two_packages).view(plan=plan)["edges"]

    assert edge["removing"] is True
    assert (edge["in_cycle"], edge["against"], edge["main"]) == (False, False, False)


def test_a_view_without_a_plan_is_as_it_always_was(shop_copy):
    view = ViewerState(shop_copy).view(root=CHECKOUT)
    text = json.dumps(view)
    assert '"planned"' not in text and '"removing"' not in text and "planned" not in view["dot"]
    export = ViewerState(shop_copy).export(CHECKOUT, "dot", False, False)
    assert "planned" not in export and "removing" not in export


def test_the_tree_and_the_source_know_a_planned_module(shop_copy):
    state = ViewerState(shop_copy, plan_path=EXAMPLE)
    tree = state.tree(root=CHECKOUT)
    rows = {c["name"]: c for c in tree["children"]}
    assert rows["loyalty"]["planned"] is True and "planned" not in rows["payment"]
    with pytest.raises(NotFound, match="planned; it has no source file yet"):
        state.source(f"{CHECKOUT}.loyalty")
    receipt = state.source(f"{CHECKOUT}.receipt")
    assert all(i["file"] == "shop/orders/checkout/receipt.py" for i in receipt["imports"])


def test_the_api_answers_a_bad_plan_with_400_and_keeps_the_last_good_one(shop_copy, tmp_path):
    plan = plan_file(tmp_path, f'[[component]]\nid = "{CHECKOUT}.loyalty"\n')
    client = TestClient(create_app(ViewerState(shop_copy, plan_path=plan)))
    bad = client.get("/api/view", params={"root": CHECKOUT, "plan": "{oops"})
    assert bad.status_code == 400 and "not JSON" in bad.json()["detail"]
    unknown = json.dumps({"import": [{"from": f"{CHECKOUT}.loyalty", "to": "shop.nope"}]})
    refused = client.get("/api/view", params={"root": CHECKOUT, "plan": unknown})
    assert refused.status_code == 400 and "from the link" in refused.json()["detail"]
    assert client.get("/api/check", params={"plan": "{}"}).json()["planned_not_built"]["components"]
    plan.write_text('[[component]]\nid = "nowhere"\n')
    assert client.post("/api/reanalyze").status_code == 400
    ids = {n["id"] for n in client.get("/api/view", params={"root": CHECKOUT}).json()["nodes"]}
    assert f"{CHECKOUT}.loyalty" in ids


def test_the_server_reads_the_plan_file_again_on_reanalyze(shop_copy, tmp_path):
    plan = plan_file(tmp_path, f'[[component]]\nid = "{CHECKOUT}.loyalty"\n')
    state = ViewerState(shop_copy, plan_path=plan)
    plan.write_text(f'[[component]]\nid = "{CHECKOUT}.gift_wrap"\n')
    state.reload()
    ids = {n["id"] for n in state.view(root=CHECKOUT)["nodes"]}
    assert f"{CHECKOUT}.gift_wrap" in ids and f"{CHECKOUT}.loyalty" not in ids


def test_a_plan_works_on_one_package_not_at_a_workspace_root(tmp_path):
    plan = plan_file(tmp_path, "")
    with pytest.raises(PlanError, match="at a workspace root, add --package"):
        ViewerState(WORKSPACE, plan_path=plan)


def test_a_planned_module_in_a_namespace_package_sits_beside_its_modules():
    code = model(("shop.web.views", "shop.core"))  # no __init__.py anywhere
    result = apply_plan(code, parse_plan('[[component]]\nid = "shop.web.forms"\n', "p"))
    forms = next(n for n in result.model.nodes if n.id == "shop.web.forms")
    assert forms.file == "shop/web/forms.py"


def test_a_planned_typescript_folder_has_no_file_of_its_own():
    code = model(("web/src/a.ts", "web/src/b.ts"), sep="/")
    plan = '[[component]]\nid = "web/src/cart"\n[[component]]\nid = "web/src/cart/Cart.ts"\n'
    nodes = {n.id: n for n in apply_plan(code, parse_plan(plan, "p")).model.nodes}
    assert (nodes["web/src/cart"].kind, nodes["web/src/cart"].file) == ("package", None)
    assert nodes["web/src/cart/Cart.ts"].file == "web/src/cart/Cart.ts"


def test_a_plan_is_a_table_of_tables():
    with pytest.raises(PlanError, match="expected tables, got list"):
        plan_from_data([], "from the link")


LOOP_PLAN = '[[import]]\nfrom = "{}"\nto = "{}"\n'


def test_a_plan_that_closes_a_loop_is_named_by_the_hint(tmp_path, capsys):
    files = {
        "archview.toml": (
            '[archview]\npackage = "app"\n\n[archview.allowed]\na = ["b"]\nb = ["a"]\n'
        ),
        "app/__init__.py": "",
        "app/a.py": "from app import b\n",
        "app/b.py": "",
    }
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    plan = plan_file(tmp_path, LOOP_PLAN.format("app.b", "app.a"))

    code, out, _ = run(capsys, "check", str(tmp_path), "--plan", str(plan))

    assert code == 1
    assert "start with b -> a (1 import)" in out


def test_a_plan_that_closes_a_loop_inside_a_nested_rules_file_is_named_too(tmp_path, capsys):
    files = {
        "archview.toml": '[archview]\npackage = "app"\n\n[archview.allowed]\nx = []\n',
        "app/__init__.py": "",
        "app/x/__init__.py": "",
        "app/x/archview.toml": '[archview.allowed]\na = ["b"]\nb = ["a"]\n',
        "app/x/a.py": "from app.x import b\n",
        "app/x/b.py": "",
    }
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    plan = plan_file(tmp_path, LOOP_PLAN.format("app.x.b", "app.x.a"))

    code, out, _ = run(capsys, "check", str(tmp_path), "--plan", str(plan))

    assert code == 1
    assert "start with b -> a (1 import)" in out


def test_the_last_plans_asked_for_through_the_link_stay_analysed(shop_copy):
    state = ViewerState(shop_copy)
    links = [
        json.dumps({"component": [{"id": f"{CHECKOUT}.new{n}"}]}) for n in range(LINK_PLANS + 1)
    ]
    for link in links[:-1]:
        state.check(plan=link)

    state.check(plan=links[0])  # asked for again, so the second is now the oldest
    state.check(plan=links[-1])

    assert list(state._link_plans) == [*links[2:-1], links[0], links[-1]]


def test_a_plan_in_the_link_needs_one_package():
    with pytest.raises(PlanError, match="works on one package, not a workspace"):
        ViewerState(WORKSPACE).view(plan="{}")


def test_watch_notices_the_plan_changing(shop_copy, tmp_path):
    plan = plan_file(tmp_path, f'[[component]]\nid = "{CHECKOUT}.loyalty"\n')
    state = ViewerState(shop_copy, plan_path=plan)
    before = state._signature()

    os.utime(plan, (1, 1))

    assert state._signature() != before


def test_check_says_when_the_code_has_everything_in_the_plan(capsys, tmp_path):
    plan = plan_file(tmp_path, f'[[component]]\nid = "{CHECKOUT}.cart"\n')

    _, out, _ = run(capsys, "check", str(SHOP), "--plan", str(plan))

    assert f"plan {plan}: all built" in out
