"use client";
import { causeLabel } from "@/lib/live/cases";
import { Heading, Panel } from "@/components/workspace/common";
import { CaseTable, LinkBadge, Waiting } from "./bits";
import { useLive } from "./provider";

/** Every case that has been looked into, newest first. */
export function Investigations() {
  const { cases } = useLive();
  const started = cases?.filter((item) => item.status !== "new") ?? [];
  return (
    <>
      <Heading
        title="Investigations"
        description="What Exhibit looked into, what it found and how long it took."
      />
      <Panel title="All investigations" action={<LinkBadge />}>
        {started.length ? (
          <CaseTable
            cases={started}
            columns={["case", "state"]}
            extra={[
              {
                head: "Found",
                cell: ({ causes: [lead] }) =>
                  lead
                    ? `${lead.service}: ${causeLabel(lead.cause_type).toLowerCase()}`
                    : "—",
              },
              { head: "Steps", cell: (item) => item.tool_log.length },
              {
                head: "Took",
                cell: ({ metrics }) =>
                  metrics ? `${Math.round(metrics.time_to_diagnosis_s)} s` : "—",
              },
            ]}
          />
        ) : (
          <Waiting title="No investigations yet">
            Open an incident and start an investigation. It shows up here.
          </Waiting>
        )}
      </Panel>
    </>
  );
}
