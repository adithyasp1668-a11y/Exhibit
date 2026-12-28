"""The story that ./demo.sh auto tells must be what really happened."""

from __future__ import annotations

import subprocess
import sys

import pytest
from conftest import ROOT
from test_autopilot import shift  # noqa: F401  the simulator with automatic fixes on

sys.path.insert(0, str(ROOT / "demo"))
import auto  # noqa: E402

from simulator import app as simulator_app  # noqa: E402


class Api:
    """Answers like the backend, straight from the store."""

    def __init__(self, svc):
        self.svc = svc

    def get(self, path):
        self.case = self.svc.get(path.split("/")[1]).model_dump(mode="json")
        return self

    def raise_for_status(self):
        return self

    def json(self):
        return self.case


def test_a_fixed_case_is_told_once_from_start_to_recovery(shift):  # noqa: F811
    case, lines = shift.handled(), []

    def sleep(_):
        shift.until(shift.at + 15)
        shift.pilot.follow()
    assert auto.follow(Api(shift.svc), case, 40, say=lines.append, sleep=sleep) == "fixed"
    told = "\n".join(lines)
    assert "deployed the fix: kubectl rollout undo deployment/checkoutservice" in told and "FIXED: The service recovered" in told
    assert "NOT MET" not in told and told.count("deployed the fix") == 1
    assert told.index("deployed the fix") < told.index("not healthy yet") < told.index("(healthy)") < told.index("FIXED")


def test_a_handed_over_case_never_claims_a_fix(shift):  # noqa: F811
    shift.rules.command = None
    case, lines = shift.handled(), []
    assert auto.follow(Api(shift.svc), case, 5, say=lines.append) == "handed_over"
    told = "\n".join(lines)
    assert "HANDED TO A PERSON" in told and "[NOT MET] Fix" in told and "deployed" not in told


def test_the_story_gives_up_when_exhibit_does_not_act(shift):  # noqa: F811
    with pytest.raises(RuntimeError, match="did not finish"):
        auto.follow(Api(shift.svc), shift.alert(), 3, say=lambda line: None, sleep=lambda _: None)


def test_the_launcher_refuses_an_unknown_mode():
    done = subprocess.run(["bash", str(ROOT / "demo.sh"), "production"], capture_output=True, text=True, timeout=10)
    assert done.returncode == 2 and "Usage" in done.stderr


def test_the_alert_token_only_goes_to_this_machine():
    assert all(url.startswith("http://127.0.0.1:") for url in simulator_app.LOCAL_BACKENDS)
