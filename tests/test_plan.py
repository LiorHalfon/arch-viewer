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
from archview.server.state import NotFound, ViewerState
from tests.builders import model
from tests.typescript_support import TS_SAMPLE, requires_typescript

ROOT = Path(__file__).parent.parent
PIZZERIA = ROOT / "examples" / "pizzeria"
EXAMPLE = PIZZERIA / "plan.example.toml"
WORKSPACE = Path(__file__).parent / "fixtures" / "workspace"
GOLDEN = Path(__file__).parent / "golden"
STATIONS = "pizzeria.kitchen.stations"


def golden(name: str, actual: str) -> None:
    path = GOLDEN / name
    if os.environ.get("UPDATE_GOLDEN"):
        path.write_text(actual)
    assert path.exists(), f"{name} is missing; run UPDATE_GOLDEN=1 uv run pytest"
    assert actual == path.read_text(), f"{name} changed; UPDATE_GOLDEN=1 to accept"


@pytest.fixture(scope="module")
def pizzeria():
    return open_project(PIZZERIA)


def plan_file(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "plan-feature.toml"
    path.write_text(text)
    return path


def applied(pizzeria, text: str):
    return apply_plan(pizzeria.model, parse_plan(text, "plan.toml"))


# ---------- reading ----------


def test_the_example_plan_reads_with_the_line_of_each_entry():
    plan = load_plan(EXAMPLE)
    assert [(c.id, c.line) for c in plan.components] == [(f"{STATIONS}.slicer", 8)]
    assert [(i.source, i.target, i.line) for i in plan.imports] == [
        (f"{STATIONS}.slicer", f"{STATIONS}.oven", 12),
        (f"{STATIONS}.boxing", f"{STATIONS}.slicer", 16),
    ]
    assert [(r.source, r.target, r.line) for r in plan.removes] == [
        (f"{STATIONS}.boxing", f"{STATIONS}.dough", 20)
    ]
    assert plan.components[0].note == "slices the baked pizza before it is boxed"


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
            '[[component]]\nid = "slicer"\n',
            r"not below pizzeria; give its full id, such as pizzeria.slicer",
        ),
        (
            '[[component]]\nid = "pizzeria.bakery.slicer"\n',
            r"goes in pizzeria.bakery, which is neither in the code",
        ),
        (
            f'[[component]]\nid = "{STATIONS}.oven.door"\n',
            r"goes in pizzeria.kitchen.stations.oven, which is a module",
        ),
        (
            '[[component]]\nid = "pizzeria.x"\n[[component]]\nid = "pizzeria.x"\n',
            r"plan.toml:3: component pizzeria.x is listed twice",
        ),
        (
            '[[import]]\nfrom = "pizzeria.nope"\nto = "pizzeria.menu"\n',
            r"from = 'pizzeria.nope' is neither a module or package",
        ),
        (
            '[[import]]\nfrom = "pizzeria.menu"\nto = "pizzeria.nope"\n',
            r"to = 'pizzeria.nope' is neither",
        ),
        (
            '[[import]]\nfrom = "pizzeria.menu"\nto = "pizzeria.menu"\n',
            r"pizzeria.menu cannot import itself",
        ),
        (
            '[[import]]\nfrom = "pizzeria.menu"\nto = "pizzeria.orders"\n' * 2,
            r"pizzeria.menu -> pizzeria.orders is listed twice",
        ),
        (
            '[[remove]]\nfrom = "pizzeria.menu"\nto = "pizzeria.orders"\n',
            r"the code has no import from pizzeria.menu to pizzeria.orders to remove",
        ),
        (
            '[[component]]\nid = "pizzeria.x"\n'
            '[[remove]]\nfrom = "pizzeria.x"\nto = "pizzeria.menu"\n',
            r"\[\[remove\]\] from = 'pizzeria.x' is only in the plan",
        ),
        ('[[import]]\nfrom = "requests"\nto = "pizzeria.menu"\n', r"from = 'requests' is neither"),
    ],
)
def test_every_name_in_a_plan_must_be_in_the_code_or_the_plan(pizzeria, text, message):
    with pytest.raises(PlanError, match=message):
        applied(pizzeria, text)


def test_a_plan_adds_its_components_and_imports_and_takes_out_its_removals(pizzeria):
    result = apply_plan(pizzeria.model, load_plan(EXAMPLE))
    slicer = next(n for n in result.model.nodes if n.id == f"{STATIONS}.slicer")
    assert (slicer.kind, slicer.parent) == ("module", STATIONS)
    assert slicer.file == "pizzeria/kitchen/stations/slicer.py"  # where it will be
    pairs = {(i.importer, i.imported) for i in result.model.imports}
    assert (f"{STATIONS}.boxing", f"{STATIONS}.slicer") in pairs
    assert (f"{STATIONS}.boxing", f"{STATIONS}.dough") not in pairs
    assert [(i.importer, i.imported) for i in result.removed] == [
        (f"{STATIONS}.boxing", f"{STATIONS}.dough")
    ]
    assert result.added == {f"{STATIONS}.slicer"}
    assert len(pizzeria.model.nodes) + 1 == len(result.model.nodes)


def test_what_the_code_already_has_counts_as_built(pizzeria):
    result = applied(
        pizzeria,
        f'[[component]]\nid = "{STATIONS}.oven"\n'
        f'[[import]]\nfrom = "{STATIONS}"\nto = "pizzeria.kitchen.inventory"\n',
    )
    assert result.added == frozenset()
    assert result.new_imports == ()
    assert result.not_built() == {
        "plan": "plan.toml",
        "components": [],
        "imports": [],
        "removes": [],
    }
    assert result.model == pizzeria.model


def test_a_planned_package_holds_the_planned_modules_below_it(pizzeria):
    result = applied(
        pizzeria,
        '[[component]]\nid = "pizzeria.billing"\n[[component]]\nid = "pizzeria.billing.tax"\n'
        '[[import]]\nfrom = "pizzeria.billing.tax"\nto = "pizzeria.menu"\n',
    )
    nodes = {n.id: n for n in result.model.nodes}
    assert (nodes["pizzeria.billing"].kind, nodes["pizzeria.billing"].file) == (
        "package",
        "pizzeria/billing/__init__.py",
    )
    assert nodes["pizzeria.billing.tax"].file == "pizzeria/billing/tax.py"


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
        capsys, "check", "examples/pizzeria", "--plan", "examples/pizzeria/plan.example.toml"
    )
    assert code == 1
    golden("pizzeria-plan-check.txt", out)
    assert "VIOLATION boxing -> slicer" in out
    assert "UNDECLARED slicer" in out
    assert "boxing -> dough" not in out.split("planned, not built")[0]  # the plan removes it


def test_check_with_a_plan_lists_what_is_not_built_in_json(capsys, tmp_path):
    plan = plan_file(tmp_path, '[[import]]\nfrom = "pizzeria.storefront"\nto = "pizzeria.menu"\n')
    code, out, _ = run(capsys, "check", str(PIZZERIA), "--plan", str(plan), "--format", "json")
    report = json.loads(out)
    assert code == 1  # the pizzeria's own planted problems
    assert report["planned_not_built"] == {
        "plan": str(plan),
        "components": [],
        "imports": [],  # storefront already imports menu: built
        "removes": [],
    }


def test_check_without_a_plan_has_no_plan_section(capsys):
    _, out, _ = run(capsys, "check", str(PIZZERIA), "--format", "json")
    assert "planned_not_built" not in json.loads(out)


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (["--update-baseline"], "--plan does not work with --update-baseline"),
        (["--stop-hook"], "--plan does not work with --stop-hook"),
    ],
)
def test_check_refuses_a_plan_where_it_means_nothing(capsys, extra, message):
    code, _, err = run(capsys, "check", str(PIZZERIA), "--plan", str(EXAMPLE), *extra)
    assert code == 2
    assert message in err


def test_check_with_a_broken_plan_could_not_run(capsys, tmp_path):
    plan = plan_file(tmp_path, '[[import]]\nfrom = "pizzeria.menu"\nto = "pizzeria.nope"\n')
    code, _, err = run(capsys, "check", str(PIZZERIA), "--plan", str(plan))
    assert code == 2
    assert f"plan {plan}:1:" in err and "pizzeria.nope" in err


def test_the_viewer_takes_a_plan_with_or_without_the_serve_command():
    for argv in (["serve", ".", "--plan", "/tmp/p.toml"], [".", "--plan", "/tmp/p.toml"]):
        args = build_parser().parse_args(_with_default_command(argv))
        assert (args.command, args.plan) == ("serve", Path("/tmp/p.toml"))


# ---------- the viewer ----------


@pytest.fixture
def pizzeria_copy(tmp_path):
    repo = tmp_path / "pizzeria"
    shutil.copytree(PIZZERIA, repo)
    return repo


def test_two_servers_on_one_repo_never_see_each_others_plan(pizzeria_copy, tmp_path):
    planned = ViewerState(pizzeria_copy, plan_path=EXAMPLE)
    plain = ViewerState(pizzeria_copy)
    ids = lambda state: {n["id"] for n in state.view(root=STATIONS)["nodes"]}  # noqa: E731
    assert f"{STATIONS}.slicer" in ids(planned)
    assert f"{STATIONS}.slicer" not in ids(plain)
    assert "plan" in planned.summary() and "plan" not in plain.summary()
    assert plain.check()["ok"] is False and "planned_not_built" not in plain.check()
    # the plan stays in memory: nothing was written next to the repo or into it
    assert sorted(p.name for p in tmp_path.iterdir()) == ["pizzeria"]
    assert not any(
        "plan" in p.name for p in pizzeria_copy.rglob("*") if p.name != "plan.example.toml"
    )


def test_a_plan_from_the_link_stays_with_the_request_that_sent_it(pizzeria_copy):
    one, two = ViewerState(pizzeria_copy), ViewerState(pizzeria_copy)
    link = json.dumps({"component": [{"id": f"{STATIONS}.slicer"}]})
    ids = lambda view: {n["id"] for n in view["nodes"]}  # noqa: E731
    assert f"{STATIONS}.slicer" in ids(one.view(root=STATIONS, plan=link))
    assert f"{STATIONS}.slicer" not in ids(one.view(root=STATIONS))
    assert f"{STATIONS}.slicer" not in ids(two.view(root=STATIONS))
    assert "plan" not in one.summary()


def test_a_link_plan_adds_to_the_plan_file(pizzeria_copy):
    state = ViewerState(pizzeria_copy, plan_path=EXAMPLE)
    link = json.dumps({"import": [{"from": f"{STATIONS}.slicer", "to": f"{STATIONS}.toppings"}]})
    edges = {(e["source"], e["target"]) for e in state.view(root=STATIONS, plan=link)["edges"]}
    assert (f"{STATIONS}.slicer", f"{STATIONS}.toppings") in edges
    assert (f"{STATIONS}.slicer", f"{STATIONS}.oven") in edges


def test_the_view_marks_what_the_plan_adds_and_removes(pizzeria_copy, monkeypatch):
    monkeypatch.chdir(ROOT)
    state = ViewerState(pizzeria_copy, plan_path=Path("examples/pizzeria/plan.example.toml"))
    view = state.view(root=STATIONS)
    golden("pizzeria-plan-view.json", json.dumps(view, indent=2) + "\n")
    nodes = {n["id"]: n for n in view["nodes"]}
    assert nodes[f"{STATIONS}.slicer"]["planned"] is True
    assert nodes[f"{STATIONS}.slicer"]["note"] == "slices the baked pizza before it is boxed"
    assert "planned" not in nodes[f"{STATIONS}.oven"]
    edges = {
        (e["source"].rsplit(".", 1)[1], e["target"].rsplit(".", 1)[1]): e for e in view["edges"]
    }
    assert edges["boxing", "slicer"]["planned"] and edges["boxing", "slicer"]["violation"]
    assert edges["boxing", "dough"]["removing"] and not edges["boxing", "dough"]["violation"]
    assert (
        "planned" not in edges["oven", "toppings"] and "removing" not in edges["oven", "toppings"]
    )
    assert 'class="module zone-pain planned"' in view["dot"]
    assert 'constraint=false class="removing"' in view["dot"]


def test_a_view_without_a_plan_is_as_it_always_was(pizzeria_copy):
    view = ViewerState(pizzeria_copy).view(root=STATIONS)
    text = json.dumps(view)
    assert '"planned"' not in text and '"removing"' not in text and "planned" not in view["dot"]


def test_the_tree_and_the_source_know_a_planned_module(pizzeria_copy):
    state = ViewerState(pizzeria_copy, plan_path=EXAMPLE)
    tree = state.tree(root=STATIONS)
    rows = {c["name"]: c for c in tree["children"]}
    assert rows["slicer"]["planned"] is True and "planned" not in rows["oven"]
    with pytest.raises(NotFound, match="planned; it has no source file yet"):
        state.source(f"{STATIONS}.slicer")
    boxing = state.source(f"{STATIONS}.boxing")
    assert all(i["file"] == "pizzeria/kitchen/stations/boxing.py" for i in boxing["imports"])


def test_the_api_answers_a_bad_plan_with_400_and_keeps_the_last_good_one(pizzeria_copy, tmp_path):
    plan = plan_file(tmp_path, f'[[component]]\nid = "{STATIONS}.slicer"\n')
    client = TestClient(create_app(ViewerState(pizzeria_copy, plan_path=plan)))
    bad = client.get("/api/view", params={"root": STATIONS, "plan": "{oops"})
    assert bad.status_code == 400 and "not JSON" in bad.json()["detail"]
    unknown = json.dumps({"import": [{"from": f"{STATIONS}.slicer", "to": "pizzeria.nope"}]})
    refused = client.get("/api/view", params={"root": STATIONS, "plan": unknown})
    assert refused.status_code == 400 and "from the link" in refused.json()["detail"]
    assert client.get("/api/check", params={"plan": "{}"}).json()["planned_not_built"]["components"]
    plan.write_text('[[component]]\nid = "nowhere"\n')
    assert client.post("/api/reanalyze").status_code == 400
    ids = {n["id"] for n in client.get("/api/view", params={"root": STATIONS}).json()["nodes"]}
    assert f"{STATIONS}.slicer" in ids


def test_the_server_reads_the_plan_file_again_on_reanalyze(pizzeria_copy, tmp_path):
    plan = plan_file(tmp_path, f'[[component]]\nid = "{STATIONS}.slicer"\n')
    state = ViewerState(pizzeria_copy, plan_path=plan)
    plan.write_text(f'[[component]]\nid = "{STATIONS}.glazer"\n')
    state.reload()
    ids = {n["id"] for n in state.view(root=STATIONS)["nodes"]}
    assert f"{STATIONS}.glazer" in ids and f"{STATIONS}.slicer" not in ids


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
