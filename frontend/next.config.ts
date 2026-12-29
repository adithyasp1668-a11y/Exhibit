import type { NextConfig } from "next";

const apiInternalUrl =
  process.env.API_INTERNAL_URL?.replace(/\/+$/, "") || "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  experimental: {
    // The backend allows a step 30 seconds, and an AI answer can take longer.
    proxyTimeout: 120_000,
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [
      // Checkout events and alerts come from the lab with their own tokens,
      // so /transactions/events and /alerts are not passed on.
      {
        source: "/api/v1/transactions/:order([0-9a-f-]{36})",
        destination: `${apiInternalUrl}/api/v1/transactions/:order`,
      },
      {
        source:
          "/api/v1/:section(session|orders|services|incidents|evidence|traces|actions|recovery)/:path*",
        destination: `${apiInternalUrl}/api/v1/:section/:path*`,
      },
      { source: "/api/v2/connection", destination: `${apiInternalUrl}/api/v2/connection` },
      { source: "/api/v2/resolutions/:path*", destination: `${apiInternalUrl}/api/v2/resolutions/:path*` },
      { source: "/api/v2/sandbox/:path*", destination: `${apiInternalUrl}/api/v2/sandbox/:path*` },
      // People read V2 and manage connections here. Event intake is for connected systems only.
      {
        source: "/api/v2/github/:step(connection|authorize|complete|service-map)",
        destination: `${apiInternalUrl}/api/v2/github/:step`,
      },
      {
        source: "/api/v2/keys/:path*",
        destination: `${apiInternalUrl}/api/v2/keys/:path*`,
      },
      {
        source: "/api/v2/transactions",
        destination: `${apiInternalUrl}/api/v2/transactions`,
      },
      {
        source: "/api/v2/transactions/:path*",
        destination: `${apiInternalUrl}/api/v2/transactions/:path*`,
      },
      {
        source: "/api/v2/incidents",
        destination: `${apiInternalUrl}/api/v2/incidents`,
      },
      {
        source: "/api/v2/incidents/:path*",
        destination: `${apiInternalUrl}/api/v2/incidents/:path*`,
      },
      {
        source: "/api/v2/plans",
        destination: `${apiInternalUrl}/api/v2/plans`,
      },
      {
        source: "/api/v2/plans/:path*",
        destination: `${apiInternalUrl}/api/v2/plans/:path*`,
      },
      {
        source: "/api/v2/policy/:environment",
        destination: `${apiInternalUrl}/api/v2/policy/:environment`,
      },
      {
        source: "/api/v2/environments",
        destination: `${apiInternalUrl}/api/v2/environments`,
      },
      {
        source: "/api/v2/audit",
        destination: `${apiInternalUrl}/api/v2/audit`,
      },
      // The API that runs today. Only what the screens use is passed on, so
      // the Alertmanager webhook is not reachable through the website.
      {
        source: "/api/:path(alerts|config)",
        destination: `${apiInternalUrl}/api/:path`,
      },
      {
        source:
          "/api/:section(incidents|exhibits|transactions|health|eval|lab|autopilot)/:path*",
        destination: `${apiInternalUrl}/api/:section/:path*`,
      },
    ];
  },
};

export default nextConfig;
