import { SLOTS, TEAMS, teamLogo, type Round } from "./bracket";
import type { Snapshot } from "./data";
import { buildModel, runMode, type ModeId, type ModeResult } from "./engines";
import type { Weather } from "./sources/weather";

export type ViewTeam = { id: string; seed: number; school: string; mascot: string; abbr: string; conf: string; color: string; alt: string; logo: string; record: string };
export type ViewSlot = { id: string; round: Round; label: string; venue: string; city: string; kickoff: string; indoor: boolean; weather: Weather | null };
export type ViewData = {
  teams: Record<string, ViewTeam>;
  slots: ViewSlot[];
  results: Record<ModeId, ModeResult>;
  sentiment: { source: string; windowStart: string | null; windowEnd: string | null; updatedAt: string | null } | null;
  quotes: Record<string, { pos?: string; neg?: string }>;
  updatedAt: string;
};

export function buildView(snap: Snapshot): ViewData {
  const model = buildModel(snap);
  const teams: Record<string, ViewTeam> = {};
  for (const t of Object.values(TEAMS)) {
    teams[t.id] = { id: t.id, seed: t.seed, school: t.school, mascot: t.mascot, abbr: t.abbr, conf: t.conf, color: t.color, alt: t.alt, logo: teamLogo(t.id), record: model.profiles[t.id].record };
  }
  return {
    teams,
    slots: SLOTS.map((s) => ({ id: s.id, round: s.round, label: s.label, venue: s.venue.name, city: s.venue.city, kickoff: s.kickoff, indoor: s.venue.indoor, weather: snap.weather[s.id] ?? null })),
    results: { crowd: runMode(snap, "crowd", model), weather: runMode(snap, "weather", model), style: runMode(snap, "style", model) },
    sentiment: snap.sentiment
      ? { source: snap.sentiment.source, windowStart: snap.sentiment.windowStart, windowEnd: snap.sentiment.windowEnd, updatedAt: snap.sentimentUpdatedAt }
      : null,
    quotes: Object.fromEntries(Object.entries(snap.sentiment?.teams ?? {}).map(([id, t]) => [id, t.quotes])),
    updatedAt: snap.updatedAt,
  };
}
