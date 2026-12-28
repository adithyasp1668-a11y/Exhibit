import type { Metadata } from "next";
import { Home } from "@/components/site/home";

export const metadata: Metadata = {
  title: "Exhibit: know why your app broke",
  description: "Exhibit finds what went wrong in your app, shows you the proof and helps you fix it safely.",
};

export default function HomePage() {
  return <Home />;
}
