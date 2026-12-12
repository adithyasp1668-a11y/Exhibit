from __future__ import annotations

import socket
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))  # simulator, eval and baseline live next to backend/


@pytest.fixture(scope="session")
def _simulator_server():
    import uvicorn

    from simulator import app as sim

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(sim.app, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            httpx.get(f"{url}/health", timeout=1.0)
            break
        except httpx.HTTPError:
            time.sleep(0.05)
    yield sim, url
    server.should_exit = True


@pytest.fixture
def simulator(_simulator_server, monkeypatch, tmp_path):
    """The cluster simulator over HTTP, with every data source pointed at it. No faults to begin with."""
    sim, url = _simulator_server
    for name in ("PROMETHEUS_URL", "JAEGER_URL", "LOKI_URL", "EXHIBIT_SIMULATOR_URL"):
        monkeypatch.setenv(name, url)
    config = tmp_path / "kubeconfig.yaml"
    config.write_text((ROOT / "simulator" / "kubeconfig.yaml").read_text().replace("http://127.0.0.1:9900", url))
    monkeypatch.setenv("KUBECONFIG", str(config))
    # The kubernetes client reads KUBECONFIG once, at import.
    from kubernetes.config import kube_config

    monkeypatch.setattr(kube_config, "KUBE_CONFIG_DEFAULT_LOCATION", str(config))
    sim.cluster.reset()
    sim.cluster.down_sources = []
    yield sim
    sim.cluster.reset()
    sim.cluster.down_sources = []
