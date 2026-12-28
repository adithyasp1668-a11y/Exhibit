import type { Metadata } from "next";
import localFont from "next/font/local";
import { Suspense } from "react";
import { EyeTransition } from "@/components/shared/eye-transition";
import "./globals.css";

const geistSans = localFont({
  src: "../../node_modules/@fontsource-variable/geist/files/geist-latin-wght-normal.woff2",
  weight: "100 900",
  variable: "--font-geist-sans",
});
const headings = localFont({
  src: "../../node_modules/@fontsource-variable/space-grotesk/files/space-grotesk-latin-wght-normal.woff2",
  weight: "300 700",
  variable: "--font-space-grotesk",
});
const mono = localFont({
  src: [
    { path: "../../node_modules/@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-400-normal.woff2", weight: "400" },
    { path: "../../node_modules/@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-500-normal.woff2", weight: "500" },
  ],
  variable: "--font-plex-mono",
  preload: false,
});

export const metadata: Metadata = {
  title: "Exhibit — Incident Investigation & Recovery",
  description:
    "Every fault leaves a fingerprint. Evidence-backed root cause analysis and safe transaction recovery.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${mono.variable} ${headings.variable} h-full antialiased`}
    >
      <body className="min-h-full bg-background text-foreground">
        <Suspense fallback={null}>
          <EyeTransition />
        </Suspense>
        {children}
      </body>
    </html>
  );
}
