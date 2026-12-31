import logging
import threading
import time
from collections.abc import Callable, Iterator

import pytest

from archkeep_hosted.jobs import Jobs, Status
from archkeep_hosted.names import Ask, Repo
from archkeep_hosted.outcomes import NoMap, Say
from archkeep_hosted.store import FORMAT, Saved


def ask_for(name: str, owner: str = "o", package: str | None = None) -> Ask:
    return Ask(Repo(owner, name), package)


def saved_for(ask: Ask) -> Saved:
    return Saved(ask.repo, ask.package or "p", "a" * 40, "1", FORMAT, 0.0, 0.0, 3, 2, ("p",))


def wait_until(check: Callable[[], bool], timeout: float = 5.0) -> None:
    end = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.002)


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class Fake:
    """A `draw` that holds the repos in `hold` until `release` is set."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.hold: set[str] = set()
        self.raises: dict[str, Exception] = {}
        self.says: dict[str, list[tuple[str, int | None]]] = {}
        self.release = threading.Event()

    def __call__(self, ask: Ask, say: Say) -> Saved:
        name = ask.repo.name
        self.calls.append(name)
        for step, files in self.says.get(name, []):
            say(step, files)
        if name in self.hold:
            assert self.release.wait(10)
        if name in self.raises:
            raise self.raises[name]
        return saved_for(ask)


@pytest.fixture
def fake() -> Iterator[Fake]:
    fake = Fake()
    yield fake
    fake.release.set()  # no worker is left blocked


@pytest.fixture
def clock() -> Clock:
    return Clock()


def jobs_for(fake: Fake, clock: Clock, **options: object) -> Jobs:
    return Jobs(fake, clock=clock, **options)  # type: ignore[arg-type]


def state_of(jobs: Jobs, ask: Ask) -> str | None:
    status = jobs.status(ask)
    return None if status is None else status.state


def finished(jobs: Jobs, ask: Ask) -> Status:
    wait_until(lambda: state_of(jobs, ask) in ("ready", "none"))
    status = jobs.status(ask)
    assert status is not None
    return status


def test_two_asks_for_one_repo_draw_once_and_cost_one(fake: Fake, clock: Clock) -> None:
    fake.hold = {"r"}
    jobs = jobs_for(fake, clock, per_hour=1)
    first = jobs.ask(ask_for("r"), "a")
    assert first.state == "waiting" or first.state == "working"
    assert jobs.ask(ask_for("r"), "a").state in ("waiting", "working")  # a reload
    assert jobs.ask(ask_for("r"), "b").state in ("waiting", "working")  # a second tab
    fake.release.set()
    done = finished(jobs, ask_for("r"))
    assert done.saved is not None
    assert jobs.ask(ask_for("r"), "a") == done  # remembered, still free
    assert fake.calls == ["r"]
    refused = jobs.ask(ask_for("other"), "a")
    assert refused.state == "none" and refused.problem is not None
    assert refused.problem.case == "hourly"


def test_letter_case_does_not_make_a_second_job(fake: Fake, clock: Clock) -> None:
    jobs = jobs_for(fake, clock)
    jobs.ask(Ask(Repo("Encode", "Uvicorn"), None), "a")
    finished(jobs, Ask(Repo("encode", "uvicorn"), None))
    jobs.ask(Ask(Repo("ENCODE", "uvicorn"), None), "a")
    assert len(fake.calls) == 1


def test_a_package_is_its_own_job(fake: Fake, clock: Clock) -> None:
    jobs = jobs_for(fake, clock)
    jobs.ask(ask_for("r"), "a")
    jobs.ask(ask_for("r", package="x/y"), "a")
    wait_until(lambda: len(fake.calls) == 2)


def test_two_run_the_third_waits_and_the_23rd_is_busy(fake: Fake, clock: Clock) -> None:
    fake.hold = {f"r{n}" for n in range(30)}
    jobs = jobs_for(fake, clock, per_hour=100)
    for n in range(2):
        jobs.ask(ask_for(f"r{n}"), "a")
    wait_until(lambda: all(state_of(jobs, ask_for(f"r{n}")) == "working" for n in range(2)))
    for n in range(2, 22):
        assert jobs.ask(ask_for(f"r{n}"), "a").state == "waiting"
    busy = jobs.ask(ask_for("r22"), "a")
    assert busy.state == "none" and busy.problem is not None and busy.problem.case == "busy"
    assert jobs.status(ask_for("r22")) is None  # busy is not remembered
    other = jobs.ask(ask_for("r23"), "b", check=True)  # a full queue still refuses a check
    assert other.problem is not None and other.problem.case == "busy"
    fake.release.set()
    wait_until(lambda: state_of(jobs, ask_for("r21")) == "ready")
    again = jobs.ask(ask_for("r22"), "a")  # a refusal left nothing behind
    assert again.problem is None
    assert finished(jobs, ask_for("r22")).saved is not None


def test_a_visitors_11th_map_in_an_hour_is_refused(fake: Fake, clock: Clock) -> None:
    jobs = jobs_for(fake, clock, per_hour=10)
    for n in range(10):
        assert jobs.ask(ask_for(f"r{n}"), "a").problem is None
    refused = jobs.ask(ask_for("r10"), "a")
    assert refused.problem is not None and refused.problem.case == "hourly"
    assert jobs.status(ask_for("r10")) is None
    assert jobs.ask(ask_for("r10"), "b").problem is None  # another visitor
    assert jobs.ask(ask_for("r11"), "a", check=True).problem is None  # never refused for this
    clock.now += 3601
    assert jobs.ask(ask_for("r12"), "a").problem is None


@pytest.mark.parametrize(
    ("passed", "minutes"),
    [(0, 60), (1, 60), (36 * 60, 24), (36 * 60 + 1, 24), (3540, 1), (3599.5, 1)],
)
def test_the_hourly_refusal_says_how_many_minutes_are_left(
    fake: Fake, clock: Clock, passed: float, minutes: int
) -> None:
    jobs = jobs_for(fake, clock, per_hour=2)
    jobs.ask(ask_for("first"), "a")
    clock.now += passed
    jobs.ask(ask_for("second"), "a")
    refused = jobs.ask(ask_for("third"), "a")  # free again when the first is an hour old
    assert refused.problem is not None and refused.problem.minutes == minutes
    clock.now += minutes * 60
    assert jobs.ask(ask_for("third"), "a").problem is None


def test_a_full_queue_is_busy_and_names_no_wait(fake: Fake, clock: Clock) -> None:
    fake.hold = {"r0", "r1"}
    jobs = jobs_for(fake, clock, workers=1, waiting=1)
    jobs.ask(ask_for("r0"), "a")
    wait_until(lambda: state_of(jobs, ask_for("r0")) == "working")
    jobs.ask(ask_for("r1"), "a")
    refused = jobs.ask(ask_for("r2"), "a")
    fake.release.set()
    assert refused.problem is not None
    assert (refused.problem.case, refused.problem.minutes) == ("busy", None)


def test_asking_for_a_remembered_map_costs_nothing(fake: Fake, clock: Clock) -> None:
    jobs = jobs_for(fake, clock, per_hour=1)
    jobs.ask(ask_for("r"), "a")
    finished(jobs, ask_for("r"))
    for _ in range(3):
        assert jobs.ask(ask_for("r"), "a").saved is not None


def test_visitors_older_than_an_hour_are_forgotten(fake: Fake, clock: Clock) -> None:
    jobs = jobs_for(fake, clock)
    jobs.ask(ask_for("r"), "a")
    clock.now += 3601
    jobs.ask(ask_for("s"), "b")
    assert len(jobs._visitors) == 1


def test_say_shows_as_step_and_files(fake: Fake, clock: Clock) -> None:
    fake.says = {"r": [("found", None), ("downloaded", 12)]}
    fake.hold = {"r"}
    jobs = jobs_for(fake, clock)
    jobs.ask(ask_for("r"), "a")

    def seen() -> bool:
        status = jobs.status(ask_for("r"))
        return status is not None and status.step == "downloaded" and status.files == 12

    wait_until(seen)
    status = jobs.status(ask_for("r"))
    assert status is not None and status.state == "working"
    fake.release.set()
    done = finished(jobs, ask_for("r"))
    assert done.saved is not None


def test_an_unexpected_error_is_logged_without_the_name_and_becomes_failed(
    fake: Fake, clock: Clock, caplog: pytest.LogCaptureFixture
) -> None:
    fake.raises = {"secret-repo": RuntimeError("boom")}
    jobs = jobs_for(fake, clock, workers=1)
    with caplog.at_level(logging.ERROR):
        jobs.ask(ask_for("secret-repo"), "a")
        failed = finished(jobs, ask_for("secret-repo"))
    assert failed.state == "none"
    assert failed.problem is not None and failed.problem.case == "failed"
    assert "Traceback" in caplog.text and "boom" in caplog.text
    assert "secret-repo" not in caplog.text
    jobs.ask(ask_for("next"), "a")  # the only worker is still alive
    assert finished(jobs, ask_for("next")).saved is not None


@pytest.mark.parametrize("case", ["github", "failed"])
def test_github_and_failed_start_over_when_asked_again(fake: Fake, clock: Clock, case: str) -> None:
    fake.raises = {"r": NoMap("github") if case == "github" else RuntimeError("x")}
    jobs = jobs_for(fake, clock)
    jobs.ask(ask_for("r"), "a")
    finished(jobs, ask_for("r"))
    del fake.raises["r"]
    again = jobs.ask(ask_for("r"), "a")
    assert again.state in ("waiting", "working") or again.problem is None
    assert finished(jobs, ask_for("r")).saved is not None


def test_a_repo_without_a_map_is_remembered(fake: Fake, clock: Clock) -> None:
    fake.raises = {"r": NoMap("typescript", language="TypeScript")}
    jobs = jobs_for(fake, clock)
    jobs.ask(ask_for("r"), "a")
    first = finished(jobs, ask_for("r"))
    assert first.problem is not None and first.problem.case == "typescript"
    assert jobs.ask(ask_for("r"), "a") == first
    assert fake.calls == ["r"]


def test_a_result_is_forgotten_after_remember_seconds(fake: Fake, clock: Clock) -> None:
    jobs = jobs_for(fake, clock, remember=600)
    assert jobs.status(ask_for("r")) is None  # nobody asked
    jobs.ask(ask_for("r"), "a")
    finished(jobs, ask_for("r"))
    clock.now += 599
    assert jobs.status(ask_for("r")) is not None
    clock.now += 2
    assert jobs.status(ask_for("r")) is None
    jobs.ask(ask_for("r"), "a")
    wait_until(lambda: fake.calls == ["r", "r"])


def test_a_map_that_is_gone_is_drawn_again(fake: Fake, clock: Clock) -> None:
    gone: set[str] = set()
    jobs = Jobs(fake, clock=clock, present=lambda saved: saved.repo.name not in gone)
    jobs.ask(ask_for("r"), "a")
    finished(jobs, ask_for("r"))
    assert jobs.ask(ask_for("r"), "a").saved is not None
    assert fake.calls == ["r"]
    gone.add("r")
    jobs.ask(ask_for("r"), "a")
    wait_until(lambda: fake.calls == ["r", "r"])


def test_a_gone_map_is_forgotten_even_when_the_new_job_is_refused(fake: Fake, clock: Clock) -> None:
    gone: set[str] = set()
    jobs = Jobs(fake, per_hour=1, clock=clock, present=lambda saved: saved.repo.name not in gone)
    jobs.ask(ask_for("r"), "a")
    assert finished(jobs, ask_for("r")).state == "ready"
    gone.add("r")
    assert jobs.status(ask_for("r")) is None  # no ready for a deleted map
    refused = jobs.ask(ask_for("r"), "a")  # a's one map this hour is used
    assert refused.state == "none" and refused.problem is not None
    assert refused.problem.case == "hourly"
    assert jobs.status(ask_for("r")) is None


def test_an_hourly_refusal_is_not_kept(fake: Fake, clock: Clock) -> None:
    jobs = jobs_for(fake, clock, per_hour=1)
    jobs.ask(ask_for("a"), "v")
    assert jobs.ask(ask_for("b"), "v").state == "none"
    clock.now += 3601
    assert jobs.ask(ask_for("b"), "v").state in ("waiting", "working")
