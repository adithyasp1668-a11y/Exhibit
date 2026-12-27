#!/usr/bin/env bash
# Cache the release images in Docker without touching kind.
set -euo pipefail
cd "$(dirname "$0")"
images=(docker.io/library/redis:alpine cr.jaegertracing.io/jaegertracing/jaeger:2.20.0 docker.io/prom/alertmanager:v0.35.1)
for app in cartservice currencyservice emailservice paymentservice productcatalogservice recommendationservice; do
  images+=("us-central1-docker.pkg.dev/online-boutique-ci/microservices-demo/$app:v0.10.8")
done
for image in "${images[@]}"; do
  if ! docker image inspect "$image" >/dev/null 2>&1; then
    docker pull "$image"
  fi
done
docker image inspect exibit-recovery:lab >/dev/null
docker image inspect "$(bash image.sh checkout)" "$(bash image.sh shipping)" >/dev/null
