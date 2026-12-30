#!/usr/bin/env bash
set -euo pipefail
src=$(realpath "${1:?Supply a clone of Online Boutique v0.10.8}")
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
git -C "$src" archive bcd27649343f6282bdf18deb3c4ede339ace7e4e LICENSE protos/demo.proto | tar -x -C "$tmp"
cp "$tmp/protos/demo.proto" journal.py delivery.py retry.py recovery/adapter.py recovery/observations.py recovery/Dockerfile "$tmp/"
docker build -t exibit-recovery:lab "$tmp"
if [[ "${2:-}" == "--test" ]]; then
  shipping=$(cat ../../infra/monitoring/lab/instrumentation/{Dockerfile,deploy.sh,tracing.go} client.go instrument.py | sha256sum | cut -c1-12)
  docker image inspect "exibit-shipping:$shipping" >/dev/null || {
    echo 'Run instrumentation/deploy.sh CLONE --build-only first' >&2; exit 1;
  }
  cp recovery/test_sandbox.py "$tmp/"
  printf 'FROM exibit-shipping:%s AS service\nFROM exibit-recovery:lab\nCOPY --from=service /server /shipping\nCOPY test_sandbox.py ./\n' "$shipping" > "$tmp/Testfile"
  docker build -t exibit-recovery:tests -f "$tmp/Testfile" "$tmp"
  docker run --network none --rm --read-only --tmpfs /data:uid=1000,gid=1000,mode=0700 --tmpfs /run:uid=1000,gid=1000,mode=0700 --tmpfs /tmp:mode=1777 --cap-drop ALL --security-opt no-new-privileges exibit-recovery:tests python -B -m unittest -v test_sandbox
fi
