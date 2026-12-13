#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../frontend"
export NEXT_TELEMETRY_DISABLED=1 NEXT_PUBLIC_API_URL=http://127.0.0.1:18001
exec node_modules/.bin/next dev -H 127.0.0.1 -p 3101
