"""The three one-step ways to run `archkeep check` in another repo (ADR 0036): the
pre-commit hook, the GitHub Action and the Claude Code plugin. CI also runs the first two
for real (`one-step` in .github/workflows/ci.yml)."""

import json
import re
import shutil
import subprocess
import sys
import textwrap
import tomllib
from pathlib import Path

import pytest
import yaml

from archkeep.cli import build_parser, main

ROOT = Path(__file__).parents[1]
PLUGIN = ROOT / "plugins" / "archkeep"
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
SYSTEM = "/usr/bin:/bin"
INSTALLED = f"{Path(sys.executable).parent}:{SYSTEM}"  # the environment's own archkeep


# The pre-commit hook


@pytest.fixture(scope="module")
def hook() -> dict:
    hook, _ = yaml.safe_load((ROOT / ".pre-commit-hooks.yaml").read_text())
    return hook


def test_the_hook_still_answers_to_its_old_id(hook):
    _, old = yaml.safe_load((ROOT / ".pre-commit-hooks.yaml").read_text())

    assert old == hook | {"id": "archview"}


def test_the_pre_commit_hook_runs_an_installed_command_once_for_the_whole_repo(hook):
    command, subcommand = hook["entry"].split()

    assert hook["id"] == "archkeep"
    assert (hook["language"], hook["pass_filenames"]) == ("python", False)
    assert command in PROJECT["scripts"]
    assert subcommand == "check"


@pytest.mark.parametrize(
    "changed",
    [
        "src/shop/db.py",
        "stubs/shop.pyi",
        "web/app.ts",
        "web/App.tsx",
        "web/node.mts",
        "web/node.cts",
        "web/old.js",
        "archkeep.toml",
        "shop/orders/checkout/archkeep.toml",
        "archkeep-baseline.json",
        "archview.toml",
        "archview-baseline.json",
        "pyproject.toml",
        "tsconfig.json",
        "packages/core/tsconfig.build.json",
    ],
)
def test_the_pre_commit_hook_runs_when_the_answer_can_change(hook, changed):
    assert re.search(hook["files"], changed)


@pytest.mark.parametrize("changed", ["README.md", "data.json", "uv.lock", "notes.toml", "py"])
def test_the_pre_commit_hook_skips_other_commits(hook, changed):
    assert not re.search(hook["files"], changed)


# The GitHub Action

ACTION = yaml.safe_load((ROOT / "action.yml").read_text())


def run_step(name: str, tmp_path: Path, on_path: str, **inputs: str) -> tuple[int, str]:
    """One shell step of the action, as a runner would run it; what it wrote to its
    output file."""
    step = next(s for s in ACTION["runs"]["steps"] if s["name"] == name)
    values = {key: spec["default"] for key, spec in ACTION["inputs"].items()} | inputs
    env = {
        key: re.sub(r"\$\{\{ inputs\.(\w+) \}\}", lambda m: values[m[1]], value)
        for key, value in step.get("env", {}).items()
    }
    output = tmp_path / "output"
    output.touch()
    env |= {"PATH": on_path, "GITHUB_ACTION_PATH": str(ROOT), "GITHUB_OUTPUT": str(output)}
    done = subprocess.run(["bash", "-eo", "pipefail", "-c", step["run"]], env=env, cwd=tmp_path)
    return done.returncode, output.read_text()


def fake(directory: Path, command: str, script: str) -> str:
    """A PATH on which `command` is `script`."""
    directory.mkdir(exist_ok=True)
    (directory / command).write_text(f"#!/bin/sh\n{script}\n")
    (directory / command).chmod(0o755)
    return f"{directory}:{SYSTEM}"


@pytest.mark.parametrize(
    ("inputs", "package", "checked"),
    [
        ({}, f"archkeep@{PROJECT['version']}", "."),
        ({"version": "latest"}, "archkeep@latest", "."),
        ({"path": "$(touch pwned) x"}, f"archkeep@{PROJECT['version']}", "$(touch pwned) x"),
    ],
)
def test_the_action_checks_the_path_with_the_release_it_comes_from(
    tmp_path, inputs, package, checked
):
    path = fake(tmp_path / "bin", "uvx", 'printf "%s\\n" "$@" > args; exit 7')

    code, _ = run_step("archkeep check", tmp_path, path, **inputs)

    args = (tmp_path / "args").read_text().splitlines()
    assert args == ["--python", PROJECT["requires-python"], package, "check", checked]
    assert code == 7  # the check's own exit code fails the job
    assert not (tmp_path / "pwned").exists()


def test_the_action_installs_uv_only_when_the_job_has_none(tmp_path):
    install = next(s for s in ACTION["runs"]["steps"] if s["name"] == "Install uv")

    assert install["if"] == "steps.uv.outputs.missing == 'true'"
    assert run_step("Look for uv", tmp_path, SYSTEM) == (0, "missing=true\n")
    (tmp_path / "output").unlink()
    assert run_step("Look for uv", tmp_path, fake(tmp_path / "bin", "uvx", "")) == (0, "")


# The Claude Code plugin


def test_the_marketplace_lists_the_plugin_under_its_own_name():
    marketplace = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
    (entry,) = marketplace["plugins"]
    manifest = json.loads((ROOT / entry["source"] / ".claude-plugin" / "plugin.json").read_text())

    assert (ROOT / entry["source"]).resolve() == PLUGIN
    assert entry["name"] == manifest["name"] == "archkeep"
    # A version would hold users on their copy until someone remembered to bump it.
    assert "version" not in entry and "version" not in manifest


def stop(cwd: Path, path: str = INSTALLED, **payload: object) -> tuple[int, str]:
    """The plugin's Stop hook, run in `cwd` as Claude Code runs it: exit code and stderr."""
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]
    command = hooks["Stop"][0]["hooks"][0]["command"]
    done = subprocess.run(
        ["sh", "-c", command],
        cwd=cwd,
        env={"PATH": path, "CLAUDE_PLUGIN_ROOT": str(PLUGIN)},
        input=json.dumps({"hook_event_name": "Stop", "stop_hook_active": False} | payload),
        capture_output=True,
        text=True,
    )
    assert done.stdout == ""
    return done.returncode, done.stderr


@pytest.fixture
def shop(tmp_path) -> Path:
    """The demo shop, with its planted cycle and broken rule, as a repo of its own."""
    repo = tmp_path / "my shop"
    shutil.copytree(ROOT / "examples" / "shop", repo)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    return repo


def test_a_failing_check_goes_back_to_the_agent(shop):
    code, err = stop(shop)

    assert code == 2
    assert "VIOLATION receipt -> cart" in err


def test_the_repo_is_checked_wherever_the_agent_has_gone(shop):
    code, err = stop(shop / "shop" / "orders" / "checkout")

    assert code == 2
    assert "VIOLATION receipt -> cart" in err


def test_the_agent_may_stop_the_second_time_in_a_row(shop):
    assert stop(shop, stop_hook_active=True) == (0, "")


def test_a_passing_check_is_silent(shop):
    (shop / "shop" / "orders" / "checkout" / "archkeep.toml").unlink()

    assert stop(shop) == (0, "")


def test_rules_in_pyproject_count(shop):
    rules = (shop / "archkeep.toml").read_text()
    (shop / "archkeep.toml").unlink()
    (shop / "pyproject.toml").write_text(re.sub(r"(?m)^(\[+)archkeep", r"\1tool.archkeep", rules))

    assert stop(shop)[0] == 2


def test_a_package_with_its_own_rules_is_checked_from_inside_it(shop):
    subprocess.run(["git", "init", "-q", str(shop.parent)], check=True)
    shutil.rmtree(shop / ".git")

    assert stop(shop)[0] == 2
    assert stop(shop.parent) == (0, "")


def test_a_check_that_cannot_run_does_not_block(shop):
    (shop / "archkeep.toml").write_text("[archkeep]\npakage = 'shop'\n")

    code, err = stop(shop)

    assert code == 0
    assert "not blocking the stop" in err


def test_nothing_runs_without_archkeep(shop):
    assert stop(shop, path=SYSTEM) == (0, "")


def test_another_projects_archview_command_is_left_alone(shop, tmp_path):
    path = fake(tmp_path / "bin", "archview", "echo 'No such command: check' >&2; exit 2")

    assert stop(shop, path=path) == (0, "")


def test_the_command_from_before_the_rename_still_runs_the_check(shop, tmp_path):
    path = fake(tmp_path / "bin", "arch-viewer", 'echo "$@" >&2; exit 2')

    assert stop(shop, path=path) == (2, f"check {shop} --stop-hook\n")


def test_rules_under_their_old_name_count(shop):
    (shop / "archkeep.toml").rename(shop / "archview.toml")

    assert stop(shop)[0] == 2


def test_a_repo_without_rules_is_never_read(tmp_path):
    path = fake(tmp_path / "bin", "archkeep", "exit 2")
    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'x'\n")

    assert stop(tmp_path, path=path) == (0, "")


# The plugin's skills

SKILLS = {path.parent.name: path.read_text() for path in sorted(PLUGIN.glob("skills/*/SKILL.md"))}


@pytest.mark.parametrize("name", SKILLS)
def test_an_agent_can_find_the_skill(name):
    _, frontmatter, _ = SKILLS[name].split("---\n", 2)
    fields = yaml.safe_load(frontmatter)

    assert fields["name"] == name
    assert "Use when" in fields["description"]
    assert len(fields["description"]) <= 1024  # the limit of agentskills.io


@pytest.mark.parametrize("name", SKILLS)
def test_the_skill_names_only_commands_that_exist(name):
    """Each command in backticks. `archkeep .` is short for `archkeep serve .`."""
    commands = re.findall(r"`archkeep\s+([^`]+)`", SKILLS[name])

    assert commands
    for command in commands:
        argv = re.sub(r"[][]", "", command).split()
        build_parser().parse_args(["serve", *argv] if argv[0] == "." else argv)


def test_the_rules_skill_says_what_the_documented_paragraph_says():
    docs = (ROOT / "docs" / "06-using-archkeep-in-a-repo.md").read_text()
    paragraph = re.search(r"```markdown\n## Architecture rules\n\n(.*?)```", docs, re.DOTALL)

    assert paragraph and paragraph[1] in SKILLS["architecture-rules"]


def test_the_setup_skill_adds_the_check_the_way_the_docs_do():
    docs = (ROOT / "docs" / "06-using-archkeep-in-a-repo.md").read_text()
    action, pre_commit = re.findall(r"```yaml\n(.*?)```", SKILLS["set-up-archkeep"], re.DOTALL)

    assert action in docs
    assert pre_commit in docs


def test_the_setup_skill_ends_with_rules_that_hold(tmp_path):
    """Step 4, on the shop with a cycle added: today's cycle passes as known, and an import
    nobody allowed still fails."""
    repo = tmp_path / "shop"
    shutil.copytree(ROOT / "examples" / "shop" / "shop", repo / "shop")
    (repo / "shop" / "orders" / "checkout" / "archkeep.toml").unlink()
    with (repo / "shop" / "orders" / "store.py").open("a") as store:
        store.write("\nimport shop.db.memory\n")
    assert main(["init", str(repo)]) == 0
    frozen = (repo / "archkeep.toml").read_text()
    comment = r"(?m)^# .*cycle.*\n(#.*\n)*fail_on_cycles = false$"  # "the comment above it"
    rules, switched = re.subn(comment, "fail_on_cycles = true", frozen)
    assert switched == 1
    (example,) = re.findall(r"```toml\n(.*?)```", SKILLS["set-up-archkeep"], re.DOTALL)
    (repo / "archkeep.toml").write_text(f"{rules}\n{textwrap.dedent(example)}")

    assert main(["check", str(repo)]) == 1
    assert main(["check", str(repo), "--update-baseline"]) == 0
    assert main(["check", str(repo)]) == 0
    with (repo / "shop" / "orders" / "store.py").open("a") as store:
        store.write("import shop.payments.fake\n")
    assert main(["check", str(repo)]) == 1
