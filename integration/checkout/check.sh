#!/usr/bin/env bash
# Build faults/guard/recovery/build.sh CLONE --test first.
set -euo pipefail
cd "$(dirname "$0")/../.."
dir=integration/checkout
image=exibit-bridge:tests
flags=()
case "${1:-}" in
  --offline)
    docker image inspect exibit-bridge:tests >/dev/null
    image=exibit-bridge:offline
    flags=(--network=none --build-arg DEPS=offline)
    ;;
  "") ;;
  *) echo "Usage: bash $0 [--offline]" >&2; exit 2 ;;
esac
docker image inspect exibit-recovery:tests >/dev/null
mapfile -t files < <(find backend/app -type f -name '*.py')
tar -cf - "${files[@]}" faults/guard/delivery.py "$dir/Dockerfile" "$dir/bridge_offline.py" |
  docker build "${flags[@]}" -q -t "$image" -f "$dir/Dockerfile" -
docker run --rm --network none --read-only --tmpfs /data:uid=1000,gid=1000,mode=0700 --tmpfs /run:uid=1000,gid=1000,mode=0700 --tmpfs /tmp:mode=1777 --cap-drop ALL --security-opt no-new-privileges "$image"
