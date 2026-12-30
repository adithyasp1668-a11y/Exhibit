/** What the backend answers, in words that say what happened and what to do next. */
export const OFFLINE =
  "The backend is not answering. Check that it is running.";

const KNOWN: Record<string, string> = {
  "Sign in required": "You’re signed out. Sign in and try again.",
  "Invalid credentials":
    "That name and code don’t match. Check both and try again.",
  "Insufficient role":
    "Your account can’t do this. Ask your administrator for the right role.",
  "No authorized role":
    "Your account has no role yet. Ask your administrator to add one.",
  "Untrusted origin":
    "The backend doesn’t accept changes from this address. Open the website at the address set as FRONTEND_ORIGIN.",
  "Same-origin request required":
    "The backend only accepts this from the website itself. Reload the page and try again.",
  "Invalid CSRF token":
    "Your sign-in changed in another tab. Reload the page and try again.",
  "Lab unavailable. Reconcile by action ID before proceeding.":
    "The lab isn’t confirming anything right now. Check again in a moment.",
  "Adapter refused this order. Check retained inputs, revision and health.":
    "The lab refused this order. Its records or the shipping service may have changed, so check both before trying again.",
  "Shipping readiness is not verified":
    "Nothing confirms that shipping is healthy, so no shipment can be sent.",
  "Order evidence changed. Review again.":
    "This order changed since you looked. Reload it and review it again.",
  "Event conflict. Order quarantined for review.":
    "The records for this order disagree, so it is on hold until a person has looked.",
  "Approval signing key unavailable":
    "Approvals aren’t set up on the server. Ask your administrator to add the signing key.",
  "Configure separate lab read and execution identities":
    "The lab connection isn’t set up on the server. Ask your administrator to add it.",
  "Checkout contract is not installed":
    "The server can’t check orders. Ask your administrator to install the checkout parts.",
  "Fault DNA unavailable. Check the investigation dependencies and model settings.":
    "The analysis isn’t available. Ask your administrator to check its setup on the server.",
  "Invalid adapter response":
    "The lab sent an answer that can’t be read. Nothing was assumed from it.",
  "Idempotency key already used with different input":
    "This step was already sent with other details. Reload the page to see what happened.",
  "Invalid request fields":
    "Some details are missing or not valid. Check them and try again.",
  "Unknown incident": "There is no incident with this number.",
  "Unknown order": "There is no order with this number.",
  "Unknown evidence": "This piece of evidence is no longer available.",
  "Unknown trace": "This request’s trace is no longer available.",
  "Unknown action": "This recovery step no longer exists.",
};

const STATUS: Record<number, string> = {
  400: "The backend couldn’t accept that. Check what you entered and try again.",
  401: "You’re signed out. Sign in and try again.",
  403: "Your account can’t do this. Ask your administrator for the right role.",
  404: "This isn’t available. It may have been removed, or the backend may be an older version.",
  409: "This changed since you looked. Reload it and try again.",
  413: "That is too long to send. Shorten it and try again.",
  422: "Some details are missing or not valid. Check them and try again.",
  429: "Too many requests. Wait a moment and try again.",
};

export function explain(detail: unknown, status: number): string {
  // The framework's own "Not Found" says nothing about what was missing.
  if (typeof detail === "string" && detail && detail !== "Not Found")
    return KNOWN[detail] ?? detail;
  if (Array.isArray(detail) && detail.length)
    return detail
      .map((item: { loc?: unknown[]; msg?: string }) => {
        const field = String(item.loc?.at(-1) ?? "").replaceAll("_", " ");
        const text = (item.msg ?? "is not valid").replace(/^Value error, /, "");
        return field ? `${field}: ${text}` : text;
      })
      .join(". ");
  if (status >= 500) return OFFLINE;
  return STATUS[status] ?? `The request didn’t work (code ${status}).`;
}
