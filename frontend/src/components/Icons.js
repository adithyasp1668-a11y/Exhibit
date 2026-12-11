"use client";

export function InboxIcon({ className = "w-4 h-4" }) {
  return (
    <svg viewBox="0 0 20 20" fill="none" className={className} aria-hidden="true">
      <rect x="2.5" y="3.5" width="15" height="13" rx="2.5" fill="#181c22" stroke="#64748b" strokeWidth="1.4" />
      <path d="M2.5 11.5H6.5L8 13.5H12L13.5 11.5H17.5" stroke="#9aa2b1" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M10 6.5V10.5M10 10.5L8 8.5M10 10.5L12 8.5" stroke="#60a5fa" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function EvaluationIcon({ className = "w-4 h-4" }) {
  return (
    <svg viewBox="0 0 20 20" fill="none" className={className} aria-hidden="true">
      <rect x="2.5" y="3" width="15" height="14" rx="2.5" fill="#181c22" stroke="#64748b" strokeWidth="1.4" />
      <rect x="5.5" y="10.5" width="2.2" height="4" rx="0.6" fill="#60a5fa" />
      <rect x="8.9" y="7" width="2.2" height="7.5" rx="0.6" fill="#48bb78" />
      <rect x="12.3" y="8.8" width="2.2" height="5.7" rx="0.6" fill="#ecc94b" />
    </svg>
  );
}

export function AlertIcon({ className = "w-4 h-4" }) {
  return (
    <svg viewBox="0 0 20 20" fill="none" className={className} aria-hidden="true">
      <path
        d="M9.13 3.6a1 1 0 0 1 1.74 0l6.2 10.85A1 1 0 0 1 16.2 16H3.8a1 1 0 0 1-.87-1.55L9.13 3.6Z"
        fill="#2b1d1f"
        stroke="#e27d7d"
        strokeWidth="1.4"
      />
      <path d="M10 7.5V11" stroke="#f4a2a2" strokeWidth="1.6" strokeLinecap="round" />
      <circle cx="10" cy="13.3" r="0.9" fill="#f4a2a2" />
    </svg>
  );
}

export function MetricIcon({ className = "w-4 h-4" }) {
  return (
    <svg viewBox="0 0 20 20" fill="none" className={className} aria-hidden="true">
      <rect x="2.5" y="3.5" width="15" height="13" rx="2.2" fill="#15181c" stroke="#5485e2" strokeWidth="1.3" />
      <path
        d="M4.5 12.5H7L8.7 7.5L11.2 13.5L13 9.5H15.5"
        stroke="#7aa3f0"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function TraceIcon({ className = "w-4 h-4" }) {
  return (
    <svg viewBox="0 0 20 20" fill="none" className={className} aria-hidden="true">
      <rect x="2.5" y="3.5" width="15" height="13" rx="2.2" fill="#15181c" stroke="#8b5cf6" strokeWidth="1.3" />
      <rect x="4.5" y="6" width="11" height="2" rx="0.8" fill="#c4b5fd" />
      <rect x="6.5" y="9.2" width="7" height="2" rx="0.8" fill="#a78bfa" />
      <rect x="9" y="12.4" width="6.5" height="2" rx="0.8" fill="#e27d7d" />
    </svg>
  );
}

export function LogIcon({ className = "w-4 h-4" }) {
  return (
    <svg viewBox="0 0 20 20" fill="none" className={className} aria-hidden="true">
      <rect x="2.5" y="3.5" width="15" height="13" rx="2.2" fill="#15181c" stroke="#d69e2e" strokeWidth="1.3" />
      <path d="M5.5 7.5L7.5 9.5L5.5 11.5" stroke="#ecc94b" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M9.5 11.5H14.5" stroke="#9aa2b1" strokeWidth="1.4" strokeLinecap="round" />
      <path d="M5.5 13.8H12.5" stroke="#64748b" strokeWidth="1.2" strokeLinecap="round" />
    </svg>
  );
}

export function EventIcon({ className = "w-4 h-4" }) {
  return (
    <svg viewBox="0 0 20 20" fill="none" className={className} aria-hidden="true">
      <path
        d="M10 2.8L16 6.2V13.8L10 17.2L4 13.8V6.2L10 2.8Z"
        fill="#15181c"
        stroke="#06b6d4"
        strokeWidth="1.3"
        strokeLinejoin="round"
      />
      <path d="M10 10L16 6.2M10 10L4 6.2M10 10V17.2" stroke="#67e8f9" strokeWidth="1.2" />
    </svg>
  );
}

export function ChangeIcon({ className = "w-4 h-4" }) {
  return (
    <svg viewBox="0 0 20 20" fill="none" className={className} aria-hidden="true">
      <rect x="2.5" y="3.5" width="15" height="13" rx="2.2" fill="#15181c" stroke="#ce5a5a" strokeWidth="1.3" />
      <path d="M6.5 7.5H10.5M8.5 5.5V9.5" stroke="#5ec28e" strokeWidth="1.4" strokeLinecap="round" />
      <path d="M9.5 12.5H13.5" stroke="#e27d7d" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

export function SupportedIcon({ className = "w-3.5 h-3.5" }) {
  return (
    <svg viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <circle cx="8" cy="8" r="6.5" fill="#1c5438" stroke="#5ec28e" strokeWidth="1.2" />
      <path d="M5.2 8.2L7.1 10.1L10.8 6.1" stroke="#a7f3d0" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function HypothesisIcon({ className = "w-3.5 h-3.5" }) {
  return (
    <svg viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <circle cx="8" cy="8" r="6.5" fill="#6e4710" stroke="#ecc94b" strokeWidth="1.2" strokeDasharray="2.5 1.8" />
      <path d="M6.6 6.2a1.5 1.5 0 0 1 2.8.6c0 .9-1.4 1.2-1.4 2.1" stroke="#fde68a" strokeWidth="1.3" strokeLinecap="round" />
      <circle cx="8" cy="11.3" r="0.75" fill="#fde68a" />
    </svg>
  );
}

export function ReviewIcon({ className = "w-4 h-4" }) {
  return (
    <svg viewBox="0 0 20 20" fill="none" className={className} aria-hidden="true">
      <rect x="4" y="3.5" width="12" height="13.5" rx="2" fill="#181c22" stroke="#64748b" strokeWidth="1.4" />
      <rect x="7" y="2.2" width="6" height="2.6" rx="1" fill="#363c47" stroke="#64748b" strokeWidth="1.1" />
      <path d="M7 10.5L9 12.5L13 8.5" stroke="#5ec28e" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function ActionGateIcon({ className = "w-4 h-4" }) {
  return (
    <svg viewBox="0 0 20 20" fill="none" className={className} aria-hidden="true">
      <path
        d="M10 2.5L16 5V9.8C16 13.5 13.4 16.4 10 17.5C6.6 16.4 4 13.5 4 9.8V5L10 2.5Z"
        fill="#181c22"
        stroke="#5485e2"
        strokeWidth="1.4"
      />
      <rect x="7.5" y="9" width="5" height="4" rx="1" fill="#3b6fd4" />
      <path d="M8.5 9V7.5a1.5 1.5 0 0 1 3 0V9" stroke="#93c5fd" strokeWidth="1.3" />
    </svg>
  );
}

export function CloseIcon({ className = "w-3.5 h-3.5" }) {
  return (
    <svg viewBox="0 0 16 16" fill="none" className={className} aria-hidden="true">
      <path d="M4.5 4.5L11.5 11.5M11.5 4.5L4.5 11.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}
