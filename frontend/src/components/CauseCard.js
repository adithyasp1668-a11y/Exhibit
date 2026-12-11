"use client";

import ExhibitTag from "@/components/ExhibitTag";
import { HypothesisIcon, SupportedIcon } from "@/components/Icons";

const CAUSE_LABEL = {
  latency: "latency",
  pod_crash: "pod crash",
  oom: "out of memory",
  bad_config: "bad config",
  cpu_saturation: "CPU saturation",
  downstream_cascade: "downstream symptom",
};

export default function CauseCard({ cause, letters, selectedExhibitId, onSelectExhibit, corrected }) {
  const confidencePct = Math.round((cause.confidence || 0) * 100);
  const barColor =
    confidencePct >= 75 ? "bg-[#10b981]" : confidencePct >= 45 ? "bg-[#f59e0b]" : "bg-[#64748b]";
  const claims = cause.claims || [];
  // The backend proof linker verifies citations; the UI never shows an uncited claim as supported.
  const isSupported = (claim) => claim.status === "supported" && claim.exhibits?.length > 0;
  const supportedCount = claims.filter(isSupported).length;
  const top = cause.rank === 1;

  return (
    <article
      className={`skeuo-panel rounded-xl p-4 sm:p-5 space-y-3.5 ${top ? "border-l-4 border-l-[#3b82f6]" : ""}`}
      aria-label={`Cause ${cause.rank}: ${cause.service}`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-2.5 min-w-0">
          <span
            className="skeuo-well w-8 h-8 rounded-md flex items-center justify-center font-mono text-xs font-bold text-[#eceef2] shrink-0"
            aria-label={`Rank ${cause.rank}`}
          >
            #{cause.rank}
          </span>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono font-semibold text-sm text-[#eceef2] break-all">{cause.service}</span>
              <span className="skeuo-badge px-2 py-0.5 rounded text-[10px] font-mono bg-[#2c3039] border border-[#414754] text-[#cbd2dd]">
                {CAUSE_LABEL[cause.cause_type] || cause.cause_type}
              </span>
              {corrected && (
                <span className="skeuo-badge px-2 py-0.5 rounded text-[10px] font-mono bg-[#78350f] border border-[#f59e0b] text-[#fde68a]">
                  overridden by reviewer
                </span>
              )}
            </div>
            <p className="text-xs sm:text-sm text-[#cbd2dd] mt-1">{cause.summary}</p>
          </div>
        </div>

        <div className="min-w-[120px] text-right">
          <div className="text-[11px] font-mono text-[#98a0ad] mb-1">
            Confidence <strong className="text-[#eceef2]">{confidencePct}%</strong>
          </div>
          <div
            className="skeuo-well h-2.5 w-28 ml-auto rounded-sm p-[2px]"
            role="meter"
            aria-valuenow={confidencePct}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label="Confidence"
          >
            <div className={`h-full rounded-[1px] ${barColor}`} style={{ width: `${confidencePct}%` }} />
          </div>
        </div>
      </div>

      <div className="space-y-2 pt-1 border-t border-[#2d323c]">
        <div className="text-[11px] font-mono text-[#98a0ad] pt-2">
          {supportedCount} of {claims.length} claims backed by evidence
        </div>
        {claims.map((claim, idx) => {
          const supported = isSupported(claim);
          return (
            <div
              key={idx}
              className={`rounded-lg p-2.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2 ${
                supported ? "skeuo-panel-flat" : "border border-dashed border-[#5b4a1f] bg-[#221d14]"
              }`}
            >
              <div className="flex items-start gap-2.5">
                <span
                  className={`skeuo-badge inline-flex items-center gap-1 shrink-0 mt-0.5 px-2 py-0.5 rounded text-[10px] font-mono font-bold uppercase border ${
                    supported
                      ? "bg-[#064e3b] border-[#10b981] text-[#6ee7b7]"
                      : "bg-[#78350f] border-[#f59e0b] text-[#fde68a]"
                  }`}
                >
                  {supported ? <SupportedIcon className="w-3 h-3" /> : <HypothesisIcon className="w-3 h-3" />}
                  {supported ? "Supported" : "Hypothesis"}
                </span>
                <span className={`text-xs leading-relaxed ${supported ? "text-[#e2e8f0]" : "text-[#d6c9a8] italic"}`}>
                  {claim.text}
                </span>
              </div>

              {supported && (
                <div className="flex flex-wrap items-center gap-1.5 shrink-0 pl-6 sm:pl-0">
                  {claim.exhibits.map((exId) => (
                    <ExhibitTag
                      key={exId}
                      id={exId}
                      letter={letters?.get(exId)}
                      active={selectedExhibitId === exId}
                      onSelect={onSelectExhibit}
                    />
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </article>
  );
}
