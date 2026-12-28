"""Read-only Exhibit entry point for the local kind lab. No model or action routes."""
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

lab = Path(__file__).resolve().parent
os.environ.update(
    EXHIBIT_SIMULATOR_URL="", EXHIBIT_AI_PROVIDER="gemini", OPENAI_API_KEY="", GEMINI_API_KEY="", GOOGLE_API_KEY="", EXHIBIT_REVIEWERS="",
    EXHIBIT_DB_PATH=str(lab / ".local/lab.db"), K8S_NAMESPACE="default",
    KUBECONFIG=str(lab / ".local/reader"), PYTHON_DOTENV_DISABLED="1",
    PROMETHEUS_URL="http://127.0.0.1:19090", LOKI_URL="http://127.0.0.1:13100",
    JAEGER_URL="http://127.0.0.1:26686",
)

from app.main import get_config, service_health
from app.tools.changes import get_recent_changes
from app.tools.jaeger import get_service_graph, get_traces
from app.tools.k8s import get_k8s_events
from app.tools.logs import get_logs

app = FastAPI(title="Exhibit · CustomWorks")


@app.get("/")
def dashboard():
    return FileResponse(lab / "index.html")


@app.get("/api/config")
def config():
    return {**get_config(), "models": [], "read_only": True, "traffic": "local catalogue probe"}


@app.get("/api/health/customworks")
def health():
    return service_health("customworks")


@app.get("/api/evidence")
def evidence():
    now = datetime.now(timezone.utc)
    start, end = (now - timedelta(minutes=5)).isoformat(), now.isoformat()
    sources = {
        "logs": get_logs("customworks", start, end, "INFO", "LOG-1"),
        "trace": get_traces("customworks", start, end, 10, "TRC-1"),
        "graph": get_service_graph(),
        "events": get_k8s_events("default", start, end, "EVT-1"),
        "changes": get_recent_changes("default", start, end, "CHG-1"),
    }
    for result in sources.values():
        result.pop("detail", None)
    return sources
