import { Suspense } from "react";
import { Plus_Jakarta_Sans, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import Sidebar from "@/components/Sidebar";

const jakartaSans = Plus_Jakarta_Sans({
  variable: "--font-jakarta-sans",
  subsets: ["latin"],
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  variable: "--font-jetbrains-mono",
  subsets: ["latin"],
  display: "swap",
});

export const metadata = {
  title: {
    default: "Exhibit — Evidence-Backed Incident Investigation",
    template: "%s · Exhibit",
  },
  description:
    "Gemini-powered root-cause localization for cloud-native systems. Every diagnosis comes with its evidence.",
};

export default function RootLayout({ children }) {
  return (
    <html
      lang="en"
      className={`${jakartaSans.variable} ${jetbrainsMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col lg:flex-row bg-[#0a0c12] text-[#eceef2] font-sans">
        <Suspense fallback={<aside className="hidden lg:block w-64 shrink-0 bg-[#10131c] border-r border-[#232a3a]" />}>
          <Sidebar />
        </Suspense>
        <main className="flex-1 min-w-0 w-full max-w-6xl mx-auto px-4 sm:px-8 py-6">
          {children}
        </main>
      </body>
    </html>
  );
}
