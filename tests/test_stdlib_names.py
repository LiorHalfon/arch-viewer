"""A component may share its name with a standard library module (ADR 0011).

`queue`, `logging` and `email` are common names for components. A `forbidden` rule that
names one is enforced, and one that names the standard library itself is refused, in the
root rules file, in a nested one and in a workspace member's.
"""

from pathlib import Path

import pytest

from archview.cli import main
from archview.rules.check import check
from archview.rules.config import Config, ConfigError, Forbidden
from tests.builders import model

REFUSED = (
    "[archview.forbidden] names {!r}, a stdlib module: stdlib imports are not analysed, "
    "so the rule could never fire\n"
)
USES_QUEUE = model(("app.a", "app.queue.worker"), ("app.b", "app.a"))


def forbid(target: str, source: str = "a") -> str:
    return f'[[archview.forbidden]]\nfrom = "{source}"\nto = "{target}"\n'


def package(folder: str, name: str) -> dict[str, str]:
    """A package `name` in `folder` whose module `a` imports its package `queue`."""
    return {
        f"{folder}/__init__.py": "",
        f"{folder}/queue/__init__.py": "",
        f"{folder}/queue/worker.py": "",
        f"{folder}/a.py": f"from {name}.queue import worker\n",
    }


ROOT = {**package("app", "app"), "archview.toml": '[archview]\npackage = "app"\n'}
NESTED = {**ROOT, **package("app/sub", "app.sub")}
MEMBER = {
    **package("core/core", "core"),
    "web/web/__init__.py": "",
    "archview.toml": '[archview.workspace]\npackages = ["core", "web"]\n',
}
# Where the rule goes, as (files, the rules file that holds it, how an error names it).
PLACES = {
    "root": (ROOT, "archview.toml", ""),
    "nested": (NESTED, "app/sub/archview.toml", "app/sub/archview.toml: "),
    "member": (MEMBER, "core/archview.toml", ""),
}
everywhere = pytest.mark.parametrize("place", sorted(PLACES))


def write(root: Path, place: str, rule: str) -> Path:
    files, rules, _ = PLACES[place]
    for name, text in {**files, rules: files.get(rules, "[archview]\n") + rule}.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


def run(capsys, *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


@everywhere
@pytest.mark.parametrize("target", ["queue", "queue.worker"])
def test_a_component_named_after_a_stdlib_module_can_be_forbidden(tmp_path, capsys, place, target):
    repo = write(tmp_path, place, forbid(target))

    code, out, err = run(capsys, "check", str(repo))

    assert (code, err) == (1, "")
    assert f"FORBIDDEN a -> {target} (1 import) forbidden by [archview.forbidden]" in out


@everywhere
@pytest.mark.parametrize("target", ["os", "os.path"])
def test_a_stdlib_module_that_is_no_component_is_refused(tmp_path, capsys, place, target):
    repo = write(tmp_path, place, forbid(target))

    code, out, err = run(capsys, "check", str(repo))

    assert (code, out) == (2, "")
    assert err == f"archview: {PLACES[place][2]}{REFUSED.format(target)}"


def test_a_nested_rule_naming_a_component_outside_its_scope_gets_the_usual_notice(tmp_path, capsys):
    repo = write(tmp_path, "nested", forbid("queue"))
    for file in ("a.py", "queue/worker.py", "queue/__init__.py"):
        (repo / "app/sub" / file).unlink()
    (repo / "app/sub/a.py").write_text("from app.queue import worker\n")

    code, out, _ = run(capsys, "check", str(repo))

    assert code == 0
    assert "names 'queue', which is not a child of app.sub" in out


def test_an_indirect_rule_may_name_such_a_component():
    config = Config(forbidden=(Forbidden("b", "queue", indirect=True),))

    (problem,) = check(USES_QUEUE, config).problems

    assert (problem.kind, problem.components) == ("forbidden", ("b", "queue"))


def test_a_part_the_component_does_not_have_is_named_as_for_any_component():
    config = Config(forbidden=(Forbidden("a", "queue.gone"),))

    with pytest.raises(ConfigError, match=r"there is no module or package app\.queue\.gone"):
        check(USES_QUEUE, config)


@pytest.mark.parametrize(
    "declared",
    [{"allowed": {"a": (), "email": ()}}, {"components": {"email": ("app.mail",)}}],
    ids=["allowed", "components"],
)
def test_a_component_the_rules_declare_before_it_has_modules_is_no_stdlib_module(declared):
    rules = Config(forbidden=(Forbidden("b", "email"),), **declared)

    assert "forbidden" not in {p.kind for p in check(USES_QUEUE, rules).problems}


def test_a_project_named_after_a_stdlib_module_has_a_root_module_to_forbid():
    platform = model(("platform.a", "platform.b"))
    config = Config(forbidden=(Forbidden("a", "platform"),))

    assert check(platform, config).problems == ()


def test_an_ignored_module_is_no_component():
    config = Config(forbidden=(Forbidden("a", "queue"),), ignored=("queue",))

    with pytest.raises(ConfigError, match="'queue', a stdlib module"):
        check(USES_QUEUE, config)


@pytest.mark.parametrize("declared", [{"language": "typescript"}, {"tsconfig": "tsconfig.json"}])
def test_declared_typescript_may_forbid_an_npm_package_with_a_stdlib_name(declared):
    web = model(("web/a", "web/b"), sep="/")

    assert check(web, Config(forbidden=(Forbidden("a", "queue"),), **declared)).problems == ()
