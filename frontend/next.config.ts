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
      {
        source: "/api/v1/:section(orders|services)/:path*",
        destination: `${apiInternalUrl}/api/v1/:section/:path*`,
      },
      // The API that runs today. Only what the screens use is passed on, so
      // the Alertmanager webhook is not reachable through the website.
      {
        source: "/api/:path(alerts|config|me)",
        destination: `${apiInternalUrl}/api/:path`,
      },
      {
        source:
          "/api/:section(incidents|exhibits|transactions|health|eval|lab)/:path*",
        destination: `${apiInternalUrl}/api/:section/:path*`,
      },
    ];
  },
};

export default nextConfig;
