#!/usr/bin/env bash
# The full demo on one machine: real backend, real Gemini calls, simulated cluster.
# No Docker or Kubernetes needed. Stop everything with Ctrl-C.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"
PY="$ROOT_DIR/backend/.venv/bin/python"
TOKENS="$ROOT_DIR/.env.demo"

[[ -x "$PY" ]] || { echo "Backend dependencies are missing. Run: make setup" >&2; exit 1; }
[[ -d frontend/node_modules ]] || { echo "Frontend dependencies are missing. Run: make setup" >&2; exit 1; }
[[ -f .env ]] || { echo "No .env file. Run: cp .env.example .env, then set GEMINI_API_KEY" >&2; exit 1; }

for port in 9900 8000 3000; do
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $port is already in use. Stop what is running there and try again." >&2
    exit 1
  fi
done

# Two reviewers, because whoever submits an alert may not approve its fix. Random tokens, kept out of git.
if [[ ! -f "$TOKENS" ]]; then
  (umask 077; "$PY" -c 'import secrets; print("EXHIBIT_REVIEWERS=" + ",".join(f"{n}:{secrets.token_urlsafe(18)}" for n in ("alice", "bob")))' > "$TOKENS")
fi

set -a
# shellcheck disable=SC1091
source .env
# shellcheck disable=SC1090
source "$TOKENS"
set +a

# Everything below points at the simulator, whatever .env says about a real cluster.
export EXHIBIT_SIMULATOR_URL=http://127.0.0.1:9900
export PROMETHEUS_URL=$EXHIBIT_SIMULATOR_URL JAEGER_URL=$EXHIBIT_SIMULATOR_URL LOKI_URL=$EXHIBIT_SIMULATOR_URL
export KUBECONFIG="$ROOT_DIR/simulator/kubeconfig.yaml" REMEDIATION_KUBECONFIG=
export EXHIBIT_DB_PATH="$ROOT_DIR/backend/demo.db"
export NEXT_PUBLIC_MOCK=0 NEXT_PUBLIC_API_URL=http://localhost:8000
export GEMINI_FALLBACK_MODELS="${GEMINI_FALLBACK_MODELS:-gemini-flash-lite-latest,gemini-3.5-flash}"
export GEMINI_TIMEOUT_S="${GEMINI_TIMEOUT_S:-30}"

echo "Checking Gemini..."
if MODEL="$(cd backend && "$PY" -W ignore -m app.preflight)"; then
  export GEMINI_MODEL="$MODEL"
else
  echo "Gemini is not answering, so investigations will fail. For a demo without it, run: make demo-offline" >&2
fi

PIDS=()
cleanup() {
  trap - INT TERM EXIT
  for pid in "${PIDS[@]:-}"; do
    [[ -n "$pid" ]] && kill "$pid" 2>/dev/null || true
  done
}
trap cleanup INT TERM EXIT

"$PY" -m uvicorn simulator.app:app --port 9900 --log-level warning & PIDS+=($!)
(cd backend && exec .venv/bin/python -m uvicorn app.main:app --port 8000 --log-level warning) & PIDS+=($!)
(cd frontend && exec node_modules/.bin/next dev -H localhost -p 3000) & PIDS+=($!)

for url in http://127.0.0.1:9900/health http://127.0.0.1:8000/health; do
  for _ in $(seq 1 60); do curl -fs -o /dev/null "$url" && break; sleep 0.25; done
done

cat <<EOF

  Exhibit       http://localhost:3000
  Model         ${GEMINI_MODEL}
  Reviewers     alice and bob, sign-in tokens in .env.demo
  Walkthrough   DEMO.md

EOF
wait
