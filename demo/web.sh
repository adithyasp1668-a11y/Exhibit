#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p demo/.local
web=$(mktemp -d "$PWD/demo/.local/web.XXXXXX")
cp -R frontend/{src,public,package.json,jsconfig.json,next.config.mjs} "$web/"
ln -s "$PWD/frontend/node_modules" "$web/node_modules"
cd "$web"
export NEXT_TELEMETRY_DISABLED=1 NEXT_PUBLIC_API_URL=http://127.0.0.1:18001
exec node_modules/.bin/next dev --webpack -H 127.0.0.1 -p 3101
