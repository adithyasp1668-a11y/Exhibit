import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ServiceGraph } from "@/components/graph/service-graph";

export default function ServicesPage() {
  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Services</h1>
        <p className="mt-1 text-xs text-muted-foreground">
          Observed topology, incoming/outgoing spans, duration, outcome, and recent changes.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Service Dependency Map</CardTitle>
          <CardDescription>
            Built dynamically with React Flow from observed telemetry — never a hardcoded diagram.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ServiceGraph nodes={[]} edges={[]} />
        </CardContent>
      </Card>
    </div>
  );
}
