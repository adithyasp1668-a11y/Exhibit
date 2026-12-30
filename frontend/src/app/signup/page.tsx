import type { Metadata } from "next";
import { Suspense } from "react";
import { SignupPage } from "@/components/site/auth";
import { PLANS } from "@/components/site/data";

export const metadata: Metadata = { title: "Sign up for Exhibit", description: "Ask for an Exhibit account. It’s free during the pilot." };

async function Form({ searchParams }: { searchParams: Promise<{ plan?: string | string[] }> }) {
  const { plan } = await searchParams;
  return <SignupPage plan={PLANS.find(({ id }) => id === plan)?.id ?? "basic"} />;
}

export default function Page(props: { searchParams: Promise<{ plan?: string | string[] }> }) {
  return (
    <Suspense fallback={<SignupPage plan="basic" />}>
      <Form {...props} />
    </Suspense>
  );
}
