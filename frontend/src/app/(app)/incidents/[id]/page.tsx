import { Suspense } from "react";
import { Investigation } from "@/components/workspace/investigation";
async function Case({ params }: { params: Promise<{ id: string }> }) {
  return <Investigation id={(await params).id} />;
}
export default function Page({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<p role="status">Loading case…</p>}>
      <Case params={params} />
    </Suspense>
  );
}
