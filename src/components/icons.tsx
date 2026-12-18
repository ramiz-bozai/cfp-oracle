import type { ModeId } from "@/lib/engines";

export function ModeIcon({ mode }: { mode: ModeId }) {
  const p = { width: 22, height: 22, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  if (mode === "smart")
    return (
      <svg {...p}>
        <path d="M3 17l5-5 4 4 8-8" />
        <path d="M15 8h5v5" />
        <path d="M4 21h16" />
      </svg>
    );
  if (mode === "luck")
    return (
      <svg {...p}>
        <rect x="3.5" y="3.5" width="17" height="17" rx="4" />
        <circle cx="8.5" cy="8.5" r="1.1" fill="currentColor" />
        <circle cx="15.5" cy="15.5" r="1.1" fill="currentColor" />
        <circle cx="12" cy="12" r="1.1" fill="currentColor" />
      </svg>
    );
  if (mode === "rest")
    return (
      <svg {...p}>
        <circle cx="12" cy="13" r="8" />
        <path d="M12 9v4l2.5 2.5M9.5 2.5h5" />
      </svg>
    );
  if (mode === "dejavu")
    return (
      <svg {...p}>
        <path d="M3 12a9 9 0 1 0 3-6.7" />
        <path d="M3 4v4h4" />
        <path d="M12 8v4l3 2" />
      </svg>
    );
  if (mode === "distraction")
    return (
      <svg {...p}>
        <path d="M12 3l9.5 16.5h-19L12 3Z" />
        <path d="M12 10v4M12 17.2v.3" />
      </svg>
    );
  if (mode === "chaos")
    return (
      <svg {...p}>
        <path d="M13 2 4 14h7l-1 8 9-12h-7l1-8Z" />
      </svg>
    );
  if (mode === "qb")
    return (
      <svg {...p}>
        <ellipse cx="12" cy="12" rx="9.5" ry="5.5" transform="rotate(-35 12 12)" />
        <path d="M9 15l6-6M10.5 10.5l1.5 1.5M12 9l1.5 1.5M9 12l1.5 1.5" />
      </svg>
    );
  if (mode === "turmoil")
    return (
      <svg {...p}>
        <path d="M4 14v-2a8 8 0 0 1 16 0v2" />
        <rect x="2.5" y="13" width="4" height="6" rx="1.5" />
        <rect x="17.5" y="13" width="4" height="6" rx="1.5" />
        <path d="M14 4.5l2-2M10 4.5l-2-2" />
      </svg>
    );
  if (mode === "cold")
    return (
      <svg {...p}>
        <path d="M12 2v20M4 7l16 10M20 7L4 17" />
        <path d="M9.5 3.5L12 6l2.5-2.5M9.5 20.5L12 18l2.5 2.5" />
      </svg>
    );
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
