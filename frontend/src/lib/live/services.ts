import type { ServiceSummary } from "../../types/contracts";
import type { Edge } from "./types";

/**
 * What each part of the shop is for. This is a description of the software (Online
 * Boutique), not something that was measured. A service that isn't listed gets none.
 */
const ROLES: Record<string, { title: string; does: string }> = {
  frontend: {
    title: "Website",
    does: "Shows the shop to customers and passes their requests on.",
  },
  loadgenerator: {
    title: "Test traffic",
    does: "Pretends to be customers so there is traffic to watch.",
  },
  checkoutservice: {
    title: "Checkout",
    does: "Places an order: takes payment, books shipping and sends the email.",
  },
  paymentservice: {
    title: "Payment",
    does: "Charges the customer’s card.",
  },
  shippingservice: {
    title: "Shipping",
    does: "Works out shipping costs and sends the order.",
  },
  cartservice: {
    title: "Shopping cart",
    does: "Remembers what each customer put in the cart.",
  },
  "redis-cart": {
    title: "Cart storage",
    does: "Stores the contents of the carts.",
  },
  productcatalogservice: {
    title: "Product catalog",
    does: "Lists the products and their details.",
  },
  currencyservice: {
    title: "Currency",
    does: "Converts prices to the customer’s currency.",
  },
  recommendationservice: {
    title: "Recommendations",
    does: "Suggests other products to look at.",
  },
  emailservice: {
    title: "Email",
    does: "Sends the order confirmation.",
  },
  adservice: {
    title: "Ads",
    does: "Picks the ads shown on the pages.",
  },
};
export function serviceRole(name: string): {
  title: string;
  does: string | null;
} {
  return Object.hasOwn(ROLES, name) ? ROLES[name] : { title: name, does: null };
}

const each = (names: string[]) => [...new Set(names)].sort();
export const callersOf = (edges: Edge[], service: string) =>
  each(edges.filter((e) => e.callee === service).map((e) => e.caller));
export const calledBy = (edges: Edge[], service: string) =>
  each(edges.filter((e) => e.caller === service).map((e) => e.callee));

/** Everything that calls a service, directly or through others. A fault in it can reach these. */
export function dependents(edges: Edge[], service: string): string[] {
  const found = new Set<string>();
  const next = [service];
  while (next.length)
    for (const caller of callersOf(edges, next.pop()!))
      if (caller !== service && !found.has(caller)) {
        found.add(caller);
        next.push(caller);
      }
  return [...found].sort();
}

export const SERVICE_STATE: Record<
  string,
  { label: string; tone: "good" | "bad" | "quiet" }
> = {
  healthy: { label: "Healthy", tone: "good" },
  degraded: { label: "Not ready", tone: "bad" },
  stale: { label: "Health check is old", tone: "quiet" },
  unknown: { label: "Health not checked", tone: "quiet" },
};
export const serviceState = (services: ServiceSummary[], name: string) =>
  SERVICE_STATE[services.find((s) => s.service === name)?.state ?? "unknown"] ??
  SERVICE_STATE.unknown;
