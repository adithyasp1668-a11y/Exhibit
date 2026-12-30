#!/usr/bin/env bash
set -euo pipefail

cd /app

PORT="${PORT:-10000}"
export ALERT_WEBHOOK_URL="http://127.0.0.1:${PORT}/api/alerts/alertmanager"
# Set but empty means a real system: no simulator, and the site no longer says "Practice data".
# Then PROMETHEUS_URL, LOKI_URL, JAEGER_URL and KUBECONFIG have to name the real ones.
export EXHIBIT_SIMULATOR_URL="${EXHIBIT_SIMULATOR_URL-http://127.0.0.1:9900}"
export PROMETHEUS_URL="${PROMETHEUS_URL:-$EXHIBIT_SIMULATOR_URL}"
export LOKI_URL="${LOKI_URL:-$EXHIBIT_SIMULATOR_URL}"
export JAEGER_URL="${JAEGER_URL:-$EXHIBIT_SIMULATOR_URL}"
export KUBECONFIG="${KUBECONFIG:-/app/simulator/kubeconfig.yaml}"
export PYTHONPATH="/app/backend:/app"

# Checkout experiments for the Sandbox page. They run in this container and need V2.
SANDBOX_PID=""
if [ "${EXHIBIT_HOSTED_SANDBOX:-}" = "1" ] && [ "${EXHIBIT_V2:-}" = "1" ]; then
  SANDBOX_DIR="$(mktemp -d)"
  # Exhibit also starts when the sandbox cannot.
  if SANDBOX_ENV="$(python -m integration.client_sandbox.hosted prepare "$SANDBOX_DIR")"; then
    eval "$SANDBOX_ENV"
    if [ "${EXHIBIT_SHOP_RECOVERY:-}" = 1 ] && [ -n "${GEMINI_API_KEY:-}" ]; then
      export GOOGLE_API_KEY="${GOOGLE_API_KEY:-$GEMINI_API_KEY}"
      export EXHIBIT_V2_GEMINI_SCOPE="${EXHIBIT_V2_GEMINI_SCOPE-$EXHIBIT_SANDBOX_WORKSPACE/test-shop}"
      export EXHIBIT_V2_GEMINI_MODEL="${EXHIBIT_V2_GEMINI_MODEL:-gemini-3.5-flash-lite}"
    fi
    PORT="$PORT" python -m integration.client_sandbox.hosted serve "$SANDBOX_DIR" &
    SANDBOX_PID=$!
  else
    echo "The sandbox could not be prepared. Exhibit starts without it."
  fi
fi

SIM_PID=""
if [ -n "$EXHIBIT_SIMULATOR_URL" ]; then
  echo "Starting Exhibit simulator on 127.0.0.1:9900 ..."
  python -m uvicorn simulator.app:app --host 127.0.0.1 --port 9900 --no-access-log &
  SIM_PID=$!
fi

cleanup() {
  trap - EXIT INT TERM
  kill -TERM ${API_PID:-} $SIM_PID $SANDBOX_PID 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# Wait briefly for simulator loopback to accept requests
for _ in $(seq 1 30); do
  [ -n "$SIM_PID" ] || break
  if python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:9900/health', timeout=1)" >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

echo "Starting Exhibit API on 0.0.0.0:${PORT} ..."
python -m uvicorn app.main:app --app-dir /app/backend --host 0.0.0.0 --port "$PORT" --workers 1 &
API_PID=$!

wait -n $SIM_PID "$API_PID"
