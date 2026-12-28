import type { Metadata } from "next";
import { LoginPage } from "@/components/site/auth";

export const metadata: Metadata = { title: "Log in to Exhibit", description: "Open your Exhibit dashboard." };

export default function Page() {
  return <LoginPage />;
}
