import { notFound } from "next/navigation";
import { WorkspaceActivity } from "@/components/live/workspace-activity";

export default function ActivityPage() {
  if (process.env.NEXT_PUBLIC_EXHIBIT_V2 !== "1") notFound();
  return <WorkspaceActivity />;
}
