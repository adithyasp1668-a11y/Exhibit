"""run.py: setting up, checking and refusing to start. The two servers themselves are not started here."""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import run  # noqa: E402


@pytest.fixture
def rehearsal(monkeypatch, tmp_path, capsys):
    """A new set of settings, loaded. Returns a function that changes some of them and says what the checks find."""
    for name in list(os.environ):
        if name.startswith(("EXHIBIT_", "GOOGLE_", "GEMINI_", "OPENAI_", "APPROVAL_", "FRONTEND_")):
            monkeypatch.delenv(name)
    assert run.init(tmp_path / "new") == 0
    settings = dotenv_values(tmp_path / "new" / "backend.env")

    def look(**changes):
        for name, value in {**settings, **changes}.items():
            monkeypatch.setenv(name, value)
        found = run.Found()
        capsys.readouterr()
        fine = run.check(found)
        shown = capsys.readouterr().out
        assert not any(code in shown for code in re.findall("[0-9a-f]{64}", " ".join(settings.values())))
        return fine, found

    look.folder, look.settings = tmp_path / "new", settings
    return look


def test_a_new_rehearsal_is_complete(rehearsal):
    fine, found = rehearsal()
    assert fine and not found.errors
    assert [text for text in found.warnings if "V1" not in text] == []
    assert any("Nothing is sent to Gemini" in text for text in found.notes)


def test_a_new_rehearsal_starts_v2_and_changes_nothing(rehearsal):
    from fastapi.testclient import TestClient

    from app.factory import create_app
    from app.store import CaseStore

    rehearsal()
    store = CaseStore(rehearsal.settings["EXHIBIT_DB_PATH"])
    app = create_app(store)
    codes = dict(item.split(":") for item in rehearsal.settings["EXHIBIT_REVIEWERS"].split(","))
    with TestClient(app) as client:
        client.headers["Authorization"] = f"Bearer {codes['reviewer']}"
        assert client.get("/api/v2/policy/staging").json()["executor_connected"] is True
        for route in ("incidents", "plans", "transactions", "audit"):
            assert client.get(f"/api/v2/{route}").json()["total"] == 0
    store.engine.dispose()


def test_every_secret_is_new_and_goes_only_where_it_is_needed(rehearsal, tmp_path):
    assert run.init(tmp_path / "other") == 0
    first, second = ({name: (folder / name).read_text() for name in ("backend.env", "connector.env", "approval-private.pem")}
                     for folder in (rehearsal.folder, tmp_path / "other"))
    codes = [set(re.findall("[0-9a-f]{64}", "".join(files.values()))) for files in (first, second)]
    assert len(codes[0]) == len(codes[1]) == 5 and not codes[0] & codes[1]
    assert "<" not in first["backend.env"] and "PRIVATE" not in first["connector.env"] + first["backend.env"]
    shared = set(re.findall("[0-9a-f]{64}", first["connector.env"]))
    assert not any(code in rehearsal.settings["EXHIBIT_REVIEWERS"] for code in shared)


def test_a_rehearsal_never_lands_in_the_repository_or_on_an_older_one(rehearsal):
    before = {path: path.read_bytes() for path in rehearsal.folder.iterdir()}
    assert run.init(rehearsal.folder) == 1 and run.init(ROOT / "rehearsal") == 1
    assert {path: path.read_bytes() for path in rehearsal.folder.iterdir()} == before and not (ROOT / "rehearsal").exists()


@pytest.mark.parametrize("changes,said", [
    ({"EXHIBIT_AUTOPILOT": "1"}, "can't both be 1"),
    ({"EXHIBIT_V2_SOURCES": "customworks/probe@staging:short"}, "at least 32 characters"),
    ({"EXHIBIT_V2_SOURCES": f"customworks/probe@staging:{'a' * 40}"}, "names the source target"),
    ({"EXHIBIT_V2_PORT_BINDING": "customworks/staging"}, "EXHIBIT_V2_PORT_BINDING needs"),
    ({"EXHIBIT_V2_MEMBERS": "stranger:customworks"}, "stranger, who cannot sign in"),
    ({"EXHIBIT_V2_POLICY": "missing.yaml"}, "missing.yaml: cannot be read"),
    ({"EXHIBIT_V2_EXECUTOR_TOKEN": ""}, "EXHIBIT_V2_EXECUTOR_TOKEN must be"),
    ({"EXHIBIT_V2_INVESTIGATOR": "integration.hybrid.cw_evidence:investigate"}, "EXHIBIT_V2_INVESTIGATOR cannot be loaded"),
    ({"APPROVAL_SIGNING_KEY_FILE": "missing.pem"}, "APPROVAL_SIGNING_KEY_FILE must be"),
    ({"EXHIBIT_REVIEWERS": "proposer:short,reviewer:short"}, "2 of 2 entries cannot be used"),
    ({"EXHIBIT_DB_PATH": "nowhere/exhibit.db"}, "EXHIBIT_DB_PATH"),
    ({"EXHIBIT_AI_PROVIDER": "other"}, "EXHIBIT_AI_PROVIDER"),
])
def test_a_wrong_setting_stops_the_start_and_is_named(rehearsal, changes, said):
    fine, found = rehearsal(**changes)
    assert not fine and any(said in text for text in found.errors)


@pytest.mark.parametrize("changes,said", [
    ({"EXHIBIT_V2_INVESTIGATOR": ""}, "a person has to find every cause"),
    ({"EXHIBIT_V2_MEMBERS": "proposer:customworks"}, "not enough reviewers"),
    ({"EXHIBIT_V2_GEMINI_SCOPE": "customworks/staging"}, "EXHIBIT_V2_GEMINI_MODEL and GOOGLE_API_KEY is empty"),
    ({"EXHIBIT_V2_GEMINI_SCOPE": "other/place", "EXHIBIT_V2_GEMINI_MODEL": "gemini-test", "GOOGLE_API_KEY": "x"}, "must be the workspace"),
])
def test_what_is_only_missing_is_a_warning(rehearsal, changes, said):
    fine, found = rehearsal(**changes)
    assert fine and any(said in text for text in found.warnings)


def test_a_port_in_use_is_named(monkeypatch):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        used = sock.getsockname()[1]
        answers = run.answers
        monkeypatch.setattr(run, "answers", lambda host, port: port == 3000 and answers(host, used))
        found = run.Found()
        run.check_ports(found)
    assert found.errors == ["Port 3000 is in use, and the website needs it. Stop the other program."]


def test_v1_needs_none_of_the_v2_settings():
    env = {name: value for name, value in os.environ.items() if not name.startswith("EXHIBIT_")}
    done = subprocess.run([sys.executable, str(ROOT / "run.py"), "check"], capture_output=True, text=True, timeout=60,
                          env={**env, "PYTHON_DOTENV_DISABLED": "1", "EXHIBIT_REVIEWERS": "alice:" + "a" * 20})
    assert "V2 is off" in done.stdout and "V2_" not in done.stdout


def test_a_sandbox_is_named_and_needs_somebody_who_may_start_it(rehearsal, tmp_path):
    file = tmp_path / "sandbox.yaml"
    file.write_text("- {workspace: customworks, environment: staging, scenarios: [CONFIG_PORT_MISMATCH], "
                    "adapter: {url: 'http://127.0.0.1:8780', token_env: EXHIBIT_V2_SANDBOX_TOKEN}}")
    fine, found = rehearsal(EXHIBIT_V2_SANDBOX=str(file), EXHIBIT_V2_SANDBOX_TOKEN="s" * 40)
    assert fine and any("CONFIG_PORT_MISMATCH" in text for text in found.notes)
    assert any("nobody may start a test fault" in text for text in found.warnings)
    fine, found = rehearsal(EXHIBIT_V2_SANDBOX=str(file), EXHIBIT_V2_SANDBOX_TOKEN="short")
    assert not fine and any("EXHIBIT_V2_SANDBOX_TOKEN" in text for text in found.errors)
    fine, found = rehearsal(EXHIBIT_V2_SANDBOX="", EXHIBIT_V2_MEMORY="nowhere_at_all")
    assert not fine and any("EXHIBIT_V2_MEMORY" in text for text in found.errors)
