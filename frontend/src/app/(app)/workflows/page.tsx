import { notFound } from "next/navigation";
import { Workflows } from "@/components/workspace/workflows";

export default function Page() {
  if (process.env.NEXT_PUBLIC_EXHIBIT_V2 !== "1") notFound();
  return <Workflows />;
}
