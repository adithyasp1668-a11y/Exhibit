"""No Docker, network, or external credentials required."""
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from threading import Event
from types import SimpleNamespace
import time

import pytest

from integration.client_sandbox import server


def test_only_active_catalogue_can_use_worker(monkeypatch):
    calls = []
    stop = Event()
    lab = server.Lab(None, [], ExitStack(), calls.append)
    end = datetime.now(timezone.utc) + timedelta(seconds=180)

    def monitor(client, sources, worker, minutes, pause):
        with pytest.raises(RuntimeError):
            lab.recovery("read")
        worker("base")
        lab.recovery("read")
        with pytest.raises(RuntimeError):
            lab.recovery("base")
        with pytest.raises(RuntimeError):
            lab.recovery("repair " + (end - timedelta(minutes=5)).isoformat())
        lab.recovery("repair " + (end + timedelta(minutes=1)).isoformat())
        stop.set()
        with pytest.raises(RuntimeError):
            lab.recovery("read")

    monkeypatch.setattr(server, "monitor", monitor)
    order = SimpleNamespace(scenario_id=server.PORT, ends_at=end)
    lab.perform(order, time.monotonic() + 180, stop)
    assert lab.window is None
    assert calls == ["base", "read", "repair " + end.isoformat()]


@pytest.mark.parametrize("remaining,wall", [(0, 120), (55, 120), (120, 50), (120, -1)])
def test_insufficient_time_blocks_worker(remaining, wall):
    lab = server.Lab(None, [], ExitStack(), lambda _: pytest.fail("worker reached"))
    lab.window = (time.monotonic() + remaining, Event(),
                  datetime.now(timezone.utc) + timedelta(seconds=wall))
    with pytest.raises(RuntimeError, match="verification time"):
        lab.recovery("read")
