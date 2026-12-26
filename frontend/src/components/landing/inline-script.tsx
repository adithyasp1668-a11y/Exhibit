"use client";

// Runs while the HTML is parsed, before the first paint. The type switch stops React
// warning about scripts it renders on the client (Next guide: preventing flash before hydration).
export function InlineScript({ html }: { html: string }) {
  return (
    <script
      type={typeof window === "undefined" ? "text/javascript" : "text/plain"}
      suppressHydrationWarning
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}
