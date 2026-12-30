#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
src=$(realpath "${1:?Pass the path of the microservices-demo Git clone}")
here=$(cd "$(dirname "$0")" && pwd)
revision=bcd27649343f6282bdf18deb3c4ede339ace7e4e
k=(kubectl --context kind-exibit-lab -n boutique)
case "${2:-}" in
  ""|--build-only) ;;
  *) echo "Expected clone path and optional --build-only" >&2; exit 2 ;;
esac
for service in checkout shipping; do
  original=us-central1-docker.pkg.dev/online-boutique-ci/microservices-demo/${service}service:v0.10.8
  current=$("${k[@]}" get deployment "${service}service" -o jsonpath='{.spec.template.spec.containers[?(@.name=="server")].image}')
  if [[ "$current" != "$original" && "$current" != exibit-"$service":* ]]; then
    echo "Unexpected $service image $current. Stopping." >&2
    exit 1
  fi
done

tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
git -C "$src" archive "$revision" LICENSE src/shippingservice src/checkoutservice | tar -x -C "$tmp"
cd "$tmp/src/checkoutservice"
# Preserve the incoming trace for conversion and attach it to existing log events.
sed -i '
  /"go.opentelemetry.io\/otel\/propagation"/a\	"go.opentelemetry.io/otel/trace"
  s/\.Convert(context.TODO(),/.Convert(ctx,/
  /func (cs \*checkoutService) PlaceOrder(/a\	log := log.WithField("trace_id", trace.SpanContextFromContext(ctx).TraceID().String())
' main.go
cd "$tmp/src/shippingservice"
# Reuse the same pinned OTel modules as the calling service.
sed 's@/src/checkoutservice@/src/shippingservice@' ../checkoutservice/go.mod > go.mod
cp ../checkoutservice/go.sum .
cp "$here/tracing.go" .
# Only change the upstream tracing stub, gRPC setup and log context.
sed -i '
  /if os.Getenv("DISABLE_TRACING")/,/^$/d
  /func initTracing()/,/^}/d
  /var srv \*grpc.Server/,/^\s*}$/c\	srv := grpc.NewServer(shippingTracing())
  s/log.Info("\[GetQuote\]/shippingLog(ctx).Info("[GetQuote]/
  s/log.Info("\[ShipOrder\]/shippingLog(ctx).Info("[ShipOrder]/
' main.go
guard=$(realpath "$here/../../../../faults/guard")
(cd "$tmp/src" && python3 "$guard/instrument.py")
for service in checkout shipping; do
  cp "$guard/client.go" "$tmp/src/${service}service/"
done
tag=$(cat "$here/Dockerfile" "$here/deploy.sh" tracing.go "$guard/client.go" "$guard/instrument.py" | sha256sum | cut -c1-12)
for service in checkout shipping; do
  cd "$tmp/src/${service}service"
  cp ../../LICENSE .
  docker build -f "$here/Dockerfile" -t "exibit-$service:$tag" .
done
if [[ "${2:-}" == "--build-only" ]]; then exit 0; fi
for service in checkout shipping; do
  kind load docker-image "exibit-$service:$tag" --name exibit-lab
done
bash "$guard/install.sh"
for service in checkout shipping; do
  cat > "$tmp/patch.yaml" <<EOF
spec:
  template:
    spec:
      containers:
        - name: server
          image: exibit-$service:$tag
          imagePullPolicy: IfNotPresent
          volumeMounts:
            - {name: lab-socket, mountPath: /run/exibit, subPath: $service, readOnly: true}
          env:
            - {name: OTEL_SERVICE_NAME, value: ${service}service}
            - {name: ENABLE_TRACING, value: "1"}
            - {name: COLLECTOR_SERVICE_ADDR, value: "otel-collector.observability:4317"}
      volumes:
        - name: lab-socket
          persistentVolumeClaim: {claimName: exibit-journal}
EOF
  "${k[@]}" patch deployment "${service}service" --type=strategic --patch-file="$tmp/patch.yaml"
  "${k[@]}" rollout status deployment/"${service}service" --timeout=150s
done
