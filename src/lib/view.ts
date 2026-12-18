import { SLOTS, TEAMS, teamLogo, type Round } from "./bracket";
import type { Snapshot } from "./data";
import { buildModel, MODE_IDS, runMode, type ModeId, type ModeResult } from "./engines";
import { hfa, probFromEdge } from "./marketRatings";
import type { Weather } from "./sources/weather";
import { actualWinners, grade, type Ledger, type Standing } from "./ledger";

export type Edge = { mode: ModeId; slotId: string; team: string; opp: string; lensP: number; mktP: number; source: string };

export type ViewTeam = { id: string; seed: number; school: string; mascot: string; abbr: string; conf: string; color: string; alt: string; logo: string; record: string };
export type ViewSlot = { id: string; round: Round; label: string; venue: string; city: string; kickoff: string; indoor: boolean; weather: Weather | null };
export type Distance = { gap: number; flips: number; games: number };
export type LensSet = { results: Record<ModeId, ModeResult>; edges: Edge[]; distance: Record<ModeId, Distance>; standings: Standing[] };
export type ViewData = LensSet & {
  free: LensSet;
  teams: Record<string, ViewTeam>;
  slots: ViewSlot[];
  sentiment: { source: string; windowStart: string | null; windowEnd: string | null; updatedAt: string | null } | null;
  quotes: Record<string, { pos?: string; neg?: string }>;
  updatedAt: string;
  marketTitle: Record<string, number>;
  ledger: Ledger;
};

export function marketProb(snap: Snapshot, model: ReturnType<typeof buildModel>, a: string, b: string, slotId: string): [number, string] {
  const k = snap.markets?.games[slotId]?.kalshi;
  if (k?.[a] && k?.[b]) return [k[a].price / (k[a].price + k[b].price), "Kalshi"];
  const slot = SLOTS.find((x) => x.id === slotId)!;
  const r = model.market.ratings;
  return [probFromEdge(r[a] - r[b] + hfa(a, b, slot)), "Market-implied"];
}

export function buildView(snap: Snapshot, ledger: Ledger): ViewData {
  const actual = actualWinners(ledger);
  const model = buildModel(snap);
  const teams: Record<string, ViewTeam> = {};
  for (const t of Object.values(TEAMS)) {
    teams[t.id] = { id: t.id, seed: t.seed, school: t.school, mascot: t.mascot, abbr: t.abbr, conf: t.conf, color: t.color, alt: t.alt, logo: teamLogo(t.id), record: model.profiles[t.id].record };
  }
  const marketP = (a: string, b: string, slotId: string) => marketProb(snap, model, a, b, slotId);
  const lensSet = (mdl: ReturnType<typeof buildModel>, which: "anchored" | "free"): LensSet => {
    const results = Object.fromEntries(MODE_IDS.map((m) => [m, runMode(snap, m, mdl, actual)])) as Record<ModeId, ModeResult>;
    const edges: Edge[] = [];
    const distance = {} as Record<ModeId, Distance>;
    for (const m of MODE_IDS) {
      let gap = 0, flips = 0;
      const games = Object.values(results[m].games).filter((g) => !actual[g.slotId]);
      for (const g of games) {
        const [mk, source] = marketP(g.a, g.b, g.slotId);
        const aSide = g.pA >= mk;
        edges.push({ mode: m, slotId: g.slotId, team: aSide ? g.a : g.b, opp: aSide ? g.b : g.a, lensP: aSide ? g.pA : 1 - g.pA, mktP: aSide ? mk : 1 - mk, source });
        gap += Math.abs(g.pA - mk);
        if (g.pA >= 0.5 !== mk >= 0.5) flips++;
      }
      distance[m] = { gap: games.length ? gap / games.length : 0, flips, games: games.length };
    }
    edges.sort((x, y) => y.lensP - y.mktP - (x.lensP - x.mktP));
    return { results, edges, distance, standings: grade(ledger, which) };
  };
  return {
    ...lensSet(model, "anchored"),
    free: lensSet(buildModel(snap, false), "free"),
    ledger,
    teams,
    slots: SLOTS.map((s) => ({ id: s.id, round: s.round, label: s.label, venue: s.venue.name, city: s.venue.city, kickoff: s.kickoff, indoor: s.venue.indoor, weather: snap.weather[s.id] ?? null })),
    marketTitle: model.market.title,
    sentiment: snap.sentiment
      ? { source: snap.sentiment.source, windowStart: snap.sentiment.windowStart, windowEnd: snap.sentiment.windowEnd, updatedAt: snap.sentimentUpdatedAt }
      : null,
    quotes: Object.fromEntries(Object.entries(snap.sentiment?.teams ?? {}).map(([id, t]) => [id, t.quotes])),
    updatedAt: snap.updatedAt,
  };
}
