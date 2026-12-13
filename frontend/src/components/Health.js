import { useEffect, useState } from "react";
import { serviceHealth } from "@/api";

const labels = {p95_latency:"P95 latency", error_rate:"Error rate", request_rate:"Throughput", memory:"Memory", cpu:"CPU", restarts:"Restarts"};

export default function Health({service}) {
  const [data, set] = useState(null);
  useEffect(() => {
    if (!service) return;
    let active = true;
    async function refresh() {
      try {
        const result = await serviceHealth(service);
        if (active) set(result);
      } catch {
        if (active) set({error:true});
      }
    }
    refresh();
    const timer = setInterval(refresh, 30000);
    return () => { active = false; clearInterval(timer); };
  }, [service]);
  if (!service) return null;
  return <section className="ex-panel rounded-xl p-4 text-xs">
    <h2 className="text-sm font-medium">Service health · {service}</h2>
    <p className="my-2 text-muted">{!data ? "Loading measurements…" : data.error ? "Measurements unavailable" :
      data.source + " · " + data.time.slice(11,19) + " UTC · Select another service in Filters"}</p>
    {data?.metrics && <dl className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-3">
      {Object.entries(labels).map(([key,label]) => {
        const item = data.metrics[key];
        return <div key={key}><dt className="text-muted">{label}</dt>
          <dd className="font-mono">{item?.status === "ok" ? item.value + item.unit : item?.status || "unavailable"}</dd></div>;
      })}
    </dl>}
  </section>;
}
