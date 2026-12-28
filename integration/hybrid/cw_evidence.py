"""Bridge the isolated lab's authenticated port measurements into Member 3's contract."""
from datetime import datetime
from integration.hybrid.cw_executor import BASE, SERVICE


async def investigate(job):
    from app.v2 import investigator as adapter
    from app.v2.contract import Report, Finding

    if (job.workspace, job.environment, job.workflow) != ("customworks", "staging", "synthetic-catalogue"):
        return await adapter.member3(job)
    readings = [e for e in job.evidence if e.source == "probe" and e.service == SERVICE and not e.stale]
    receipts = [e.evidence_ref for e in job.evidence if e.source == "probe" and e.kind == "event"]
    calls = [e for e in readings if e.kind == "request" and e.probe
             and "trace://" + (e.probe.trace_id or "") in receipts]
    if (len(calls) != 1 or calls[0].healthy is not False or not calls[0].probe
            or calls[0].probe.check != "connection_refused" or calls[0].deployed_sha != BASE
            or calls[0].probe.dependency != "catalogue-listener"):
        return await adapter.member3(job)
    call = calls[0]
    trace = call.probe.trace_id
    inputs = {"refusal": call}
    for name, key in (("running", "PORT"), ("target", "EXPECTED_PORT")):
        selected = [e for e in readings if key in e.config and e.observed_at == call.observed_at]
        if len(selected) != 1:
            return await adapter.member3(job)
        item = selected[0]
        if (item.deployed_sha != BASE or item.observed_at != call.observed_at or
                item.evidence_id != f"observation:probe/{name}-{trace}" or
                item.config[key] != ("4001" if name == "running" else "4000")):
            return await adapter.member3(job)
        inputs[name] = item

    scope = dict(workspace=job.workspace, environment=job.environment, service=SERVICE,
                 dependency=call.probe.dependency, deployed_sha=BASE)
    observations = [
        dict(**scope, evidence_id=name, observed_at=adapter.stamp(datetime.fromisoformat(call.observed_at)),
             freshness="fresh", source=source, kind=kind, value=value, trace_id=trace)
        for name, source, kind, value in [
            ("running", "config", "deployed_port", int(inputs["running"].config["PORT"])),
            ("target", "registry", "intended_port", int(inputs["target"].config["EXPECTED_PORT"])),
            ("refusal", "trace", "connection_refused", None)]]
    snapshot = adapter.Snapshot.model_validate(dict(**scope, incident_id=job.incident_id,
        trace_id=trace, as_of=adapter.stamp(), observations=observations))
    result = await adapter.investigate(snapshot, verified_port_ids=("running", "target"))
    return Report(incident_id=job.incident_id, findings=[
        Finding(service=SERVICE, summary=item["reason"],
                supporting_ids=[inputs[k].evidence_id for k in item["supporting_ids"]],
                conflicting_ids=[inputs[k].evidence_id for k in item["conflicting_ids"]],
                uncertainty="Synthetic staging read only. Customer impact is unknown.")
        for item in result["ranked_findings"]],
        gaps=[adapter.GAPS.get(k, k) for k in result["gaps"] if k != "event"][:10])
