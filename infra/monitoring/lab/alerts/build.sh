#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
cd "$(dirname "$0")/../../../.."
dir=infra/monitoring/lab/alerts
# Limit the context to source code. Never copy a developer's database or .env.
mapfile -t files < <(find backend/app -type f -name '*.py' | LC_ALL=C sort)
files+=("$dir/Dockerfile" "$dir/receiver.py")
tag=$(sha256sum "${files[@]}" | sha256sum | cut -c1-12)
image="exibit-alert-receiver:$tag"
tar -cf - "${files[@]}" | docker build -f "$dir/Dockerfile" -t "$image" - >&2
kind load docker-image "$image" --name exibit-lab >&2
echo "$image"
