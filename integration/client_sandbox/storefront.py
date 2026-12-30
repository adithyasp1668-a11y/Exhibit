"""Read-only local storefront for the existing isolated catalogue worker."""
from contextlib import contextmanager
from pathlib import Path
import socket
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from integration.hybrid.cw_lab import serve


def create(worker):
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)

    @app.get("/")
    def index():
        return HTMLResponse(Path(__file__).with_name("shop.html").read_text(encoding="utf-8"))

    @app.get("/catalogue")
    def catalogue():
        try:
            data = worker("product")
            healthy = data["ok"] is True
        except (RuntimeError, KeyError, OSError, ValueError):
            return JSONResponse({"error": "Probe unavailable"}, status_code=503)
        return JSONResponse(data, status_code=200 if healthy else 503,
                            headers={"Cache-Control": "no-store"})

    return app


@contextmanager
def shop(worker, port):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))
        with serve(create(worker), sock):
            yield f"http://127.0.0.1:{sock.getsockname()[1]}"
