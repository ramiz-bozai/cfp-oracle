import type { ModeId } from "@/lib/engines";

export const MODES: Record<ModeId, { name: string; kicker: string; desc: string; method: string; accent: string }> = {
  crowd: {
    name: "Crowd Sentiment",
    kicker: "Wisdom of the mob",
    desc: "r/CFB mood and buzz, plus which way the betting money is moving.",
    method: "Vegas line + line movement ×1.5 + r/CFB sentiment and volume",
    accent: "#e879f9",
  },
  weather: {
    name: "Weather Wizard",
    kicker: "Mother Nature decides",
    desc: "Kickoff forecasts, home-climate toughness, altitude, body clocks and travel.",
    method: "60% baseline strength + cold, heat, wind, rain, dome, altitude, body clock and road miles",
    accent: "#38bdf8",
  },
  style: {
    name: "Style Clash",
    kicker: "Matchups over rankings",
    desc: "Run game vs. run defense, passing vs. coverage, trenches and turnovers.",
    method: "Unit-vs-unit matchups from season stats, weighted by how often each team runs or passes",
    accent: "#fbbf24",
  },
};

const lum = (hex: string) => {
  const n = parseInt(hex.replace("#", ""), 16);
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

const mix = (hex: string, amt: number) => {
  const n = parseInt(hex.replace("#", ""), 16);
  const ch = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) => Math.round(v + (255 - v) * amt));
  return `#${ch.map((v) => v.toString(16).padStart(2, "0")).join("")}`;
};

export function vivid(color: string, alt: string) {
  if (lum(color) > 0.06) return color;
  if (lum(alt) > 0.12 && lum(alt) < 0.9) return alt;
  return mix(color, 0.4);
}
