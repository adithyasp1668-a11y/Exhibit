import { SandboxPlayground } from "@/components/live/sandbox-playground";
import { notFound } from "next/navigation";
import { Heading } from "@/components/workspace/common";

export default function SandboxPage() {
  if (process.env.NEXT_PUBLIC_EXHIBIT_V2 !== "1") notFound();
  return <>
    <Heading title="Sandbox playground" description="Experiments run against an isolated test application." />
    <SandboxPlayground />
  </>;
}
