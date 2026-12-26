import { BarChart3 } from "lucide-react";
import { EmptyState } from "@/components/shared/empty-state";

export default function EvaluationPage() {
  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Evaluation</h1>
        <p className="mt-1 text-xs text-muted-foreground">
          Matched comparisons of Exibit Fault DNA vs single-prompt Gemini baseline (and HolmesGPT where comparable). All attempts and misses retained.
        </p>
      </div>

      <EmptyState
        icon={BarChart3}
        title="No evaluation runs recorded"
        description="Connect to M2 GET /api/v1/evaluation to display measured accuracy, abstentions, citation checks, model ID, latency, and token usage."
      />
    </div>
  );
}
