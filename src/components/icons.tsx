import type { ModeId } from "@/lib/engines";

export function ModeIcon({ mode }: { mode: ModeId }) {
  const p = { width: 22, height: 22, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  if (mode === "crowd")
    return (
      <svg {...p}>
        <path d="M3 18c0-2.8 2.7-4.5 6-4.5s6 1.7 6 4.5" />
        <circle cx="9" cy="7.5" r="3.2" />
        <path d="M16 4.6a3 3 0 0 1 0 5.8M18 13.8c1.9.6 3 2 3 4.2" />
      </svg>
    );
  if (mode === "weather")
    return (
      <svg {...p}>
        <path d="M7 18h10a4 4 0 0 0 .6-7.95A6 6 0 0 0 6.2 11 3.5 3.5 0 0 0 7 18Z" />
        <path d="M9 21l1-2M13 21l1-2" />
      </svg>
    );
  return (
    <svg {...p}>
      <path d="M4 4l6 6M10 4L4 10M14 14l6 6M20 14l-6 6" />
      <circle cx="17" cy="7" r="3" />
      <circle cx="7" cy="17" r="3" />
    </svg>
  );
}

export function TrophyIcon() {
  return (
    <svg className="trophy" width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0V4Z" />
      <path d="M17 5h3v2a3 3 0 0 1-3 3M7 5H4v2a3 3 0 0 0 3 3" />
    </svg>
  );
}
