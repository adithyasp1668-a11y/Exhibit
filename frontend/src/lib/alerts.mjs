export function generatedName(service, suffix) {
  return service.trim().replace(/(^|-)([a-z0-9])/g, (_, prefix, letter) => letter.toUpperCase()) + suffix;
}

export function validateAlert(form) {
  const payload = {};
  const errors = {};
  for (const key of ["service", "alert_name", "metric", "threshold", "observed_value", "severity", "summary"]) {
    payload[key] = form[key]?.trim() || "";
  }
  if (payload.service.length > 63 || !/^[a-z0-9]([-a-z0-9]*[a-z0-9])?$/.test(payload.service)) {
    errors.service = "Use 1–63 lowercase letters or digits. Hyphens are allowed between characters.";
  }
  if (!payload.alert_name || [...payload.alert_name].length > 200) {
    errors.alert_name = "Enter an alert name of 1–200 characters.";
  }
  if (!payload.metric) errors.metric = "Enter the metric that triggered the alert.";
  if (!payload.threshold) errors.threshold = "Enter the threshold, including units where applicable.";
  if (!payload.observed_value) payload.observed_value = "threshold exceeded";
  return { payload, errors };
}
