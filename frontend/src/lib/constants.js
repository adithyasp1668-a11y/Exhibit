export const BOUTIQUE_SERVICES = [
  "frontend",
  "productcatalogservice",
  "paymentservice",
  "checkoutservice",
  "recommendationservice",
  "cartservice",
  "shippingservice",
  "currencyservice",
  "emailservice",
  "adservice",
  "redis-cart",
];

export const CAUSE_TYPES = ["latency", "pod_crash", "oom", "bad_config", "cpu_saturation", "downstream_cascade"];

/** Alert presets for the submit form, one per fault type in the README. */
export const ALERT_PRESETS = [
  {
    id: "latency",
    label: "Latency",
    alert_name: "HighLatency",
    metric: "http_request_duration_p95_ms",
    threshold: "> 250ms for 2m",
    observed_value: "780ms",
  },
  {
    id: "errors",
    label: "Error rate",
    alert_name: "HighErrorRate",
    metric: "grpc_error_rate_pct",
    threshold: "> 5% for 1m",
    observed_value: "42%",
  },
  {
    id: "memory",
    label: "Memory",
    alert_name: "MemoryNearLimit",
    metric: "container_memory_working_set_mb",
    threshold: "> 220MB for 1m",
    observed_value: "256MB",
  },
  {
    id: "restarts",
    label: "Restarts",
    alert_name: "PodRestarts",
    metric: "kube_pod_container_status_restarts_total",
    threshold: ">= 2 in 5m",
    observed_value: "3 restarts",
  },
];
