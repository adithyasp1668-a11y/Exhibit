"use client";

import { useState } from "react";

const TIERS = [
  {
    name: "Edge",
    nodes: [{ id: "frontend", label: "frontend", role: "Web storefront" }],
  },
  {
    name: "Core & Checkout",
    nodes: [
      { id: "productcatalogservice", label: "productcatalog", role: "Product catalog" },
      { id: "cartservice", label: "cartservice", role: "Shopping cart" },
      { id: "checkoutservice", label: "checkout", role: "Order orchestrator" },
      { id: "recommendationservice", label: "recommendation", role: "Related items" },
    ],
  },
  {
    name: "Downstream & Data",
    nodes: [
      { id: "paymentservice", label: "payment", role: "Card charging" },
      { id: "shippingservice", label: "shipping", role: "Shipping quotes" },
      { id: "currencyservice", label: "currency", role: "FX conversion" },
      { id: "emailservice", label: "email", role: "Order receipts" },
      { id: "adservice", label: "adservice", role: "Ad banners" },
      { id: "redis-cart", label: "redis-cart", role: "Cart storage" },
    ],
  },
];

export default function ServiceBlastRadius({ incident, onSelectExhibit }) {
  const [focusedService, setFocusedService] = useState(null);

  const rootCauseService = incident?.causes?.[0]?.service;
  const alertService = incident?.service;

  const knownBoutiqueIds = new Set(TIERS.flatMap((t) => t.nodes.map((n) => n.id)));
  const discoveredIds = Array.from(
    new Set(
      [
        alertService,
        ...(incident?.causes || []).map((c) => c.service),
        ...(incident?.tool_log || []).map((t) => t.args?.service),
      ].filter(Boolean)
    )
  );
  const isCustomCluster = discoveredIds.some((id) => !knownBoutiqueIds.has(id));

  const tiersToRender = isCustomCluster
    ? [
        {
          name: "Investigated Services",
          nodes: discoveredIds.map((id) => ({
            id,
            label: id,
            role: id === alertService ? "Alerting service" : "Dependency",
          })),
        },
      ]
    : TIERS;

  // Map each service to exhibits gathered for it
  const serviceExhibits = {};
  (incident?.tool_log || []).forEach((entry) => {
    const svc = entry.args?.service;
    if (svc && entry.exhibits?.length) {
      serviceExhibits[svc] = [...(serviceExhibits[svc] || []), ...entry.exhibits];
    }
  });
  (incident?.causes || []).forEach((c) => {
    const exs = (c.claims || []).flatMap((cl) => cl.exhibits || []);
    if (c.service && exs.length) {
      serviceExhibits[c.service] = Array.from(
        new Set([...(serviceExhibits[c.service] || []), ...exs])
      );
    }
  });

  const handleNodeClick = (svcId) => {
    setFocusedService(svcId);
    const firstEx = serviceExhibits[svcId]?.[0];
    if (firstEx && onSelectExhibit) {
      onSelectExhibit(firstEx);
    }
  };

  return (
    <section className="ex-panel rounded-xl p-4 space-y-3" aria-label="Service blast radius">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-foreground">
            Service Blast-Radius Map
          </h2>
          <p className="text-caption text-muted">
            Click any service to jump to its telemetry evidence.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-label font-mono text-muted">
          <span className="inline-flex items-center gap-1.5">
            <span className="ex-led bg-critical" /> Root cause
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="ex-led bg-warning" /> Alerting
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="ex-led bg-positive" /> Healthy
          </span>
        </div>
      </div>

      <div className="ex-well rounded-lg p-3 space-y-3">
        {tiersToRender.map((tier) => (
          <div key={tier.name} className="space-y-1.5">
            <div className="text-label font-mono uppercase tracking-wider text-subtle">
              {tier.name}
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-2">
              {tier.nodes.map((node) => {
                const isRoot = rootCauseService === node.id;
                const isAlert = !isRoot && alertService === node.id;
                const exCount = serviceExhibits[node.id]?.length || 0;
                const isFocused = focusedService === node.id;

                const borderCls = isRoot
                  ? "border-[#ce5a5a] bg-[#26161b]"
                  : isAlert
                  ? "border-[#d69e2e] bg-[#241e14]"
                  : isFocused
                  ? "border-[#5485e2] bg-[#171d2c]"
                  : "border-line bg-surface";

                const ledCls = isRoot
                  ? "bg-critical"
                  : isAlert
                  ? "bg-warning"
                  : "bg-positive";

                return (
                  <button
                    key={node.id}
                    type="button"
                    onClick={() => handleNodeClick(node.id)}
                    className={`rounded-lg border px-2.5 py-2 text-left transition-colors hover:border-[#5485e2] cursor-pointer ${borderCls}`}
                  >
                    <div className="flex items-center justify-between gap-1.5">
                      <span className="font-mono text-caption font-semibold text-foreground truncate">
                        {node.label}
                      </span>
                      <span className={`ex-led shrink-0 ${ledCls}`} />
                    </div>
                    <div className="flex items-center justify-between gap-1 mt-1">
                      <span className="text-label text-muted truncate">
                        {isRoot ? "Root cause" : isAlert ? "Alerting" : node.role}
                      </span>
                      {exCount > 0 && (
                        <span className="font-mono text-[9px] px-1 py-0.5 rounded bg-raised text-ice border border-edge">
                          {exCount} ex
                        </span>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
