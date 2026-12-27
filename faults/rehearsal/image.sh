#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../guard"
tag=$(cat ../../infra/monitoring/lab/instrumentation/{Dockerfile,deploy.sh,tracing.go} client.go instrument.py | sha256sum | cut -c1-12)
echo "exibit-$1:$tag"
