import { SLOTS, TEAMS, type Slot } from "./bracket";
import type { Snapshot } from "./data";

export const SIGMA = 13.5;
function erf(x: number) {
  const s = Math.sign(x);
  const a = Math.abs(x);
  const t = 1 / (1 + 0.3275911 * a);
  const y = 1 - ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-a * a);
  return s * y;
}
export const probFromEdge = (edge: number) => 0.5 * (1 + erf(edge / (SIGMA * Math.SQRT2)));
export function edgeFromProb(p: number) {
  const q = Math.min(0.995, Math.max(0.005, p));
  let lo = -60, hi = 60;
  for (let i = 0; i < 50; i++) {
    const mid = (lo + hi) / 2;
    if (probFromEdge(mid) < q) lo = mid;
    else hi = mid;
  }
  return (lo + hi) / 2;
}

export const hfa = (a: string, b: string, slot: Slot) => (slot.campusHost === a ? 3 : slot.campusHost === b ? -3 : 0);

export function titleOdds(r: Record<string, number>): Record<string, number> {
  const dist: Record<string, Record<string, number>> = {};
  for (const slot of SLOTS) {
    const [da, db] = slot.feeds.map((f) => ("team" in f ? { [f.team]: 1 } : dist[f.winnerOf]));
    const out: Record<string, number> = {};
    for (const [a, pa] of Object.entries(da)) {
      for (const [b, pb] of Object.entries(db)) {
        const p = probFromEdge(r[a] - r[b] + hfa(a, b, slot));
        out[a] = (out[a] ?? 0) + pa * pb * p;
        out[b] = (out[b] ?? 0) + pa * pb * (1 - p);
      }
    }
    dist[slot.id] = out;
  }
  return dist.FINAL;
}

export type MarketRatings = { ratings: Record<string, number>; title: Record<string, number>; source: string };

export function fitMarketRatings(snap: Snapshot, fallback: Record<string, number>): MarketRatings {
  const ids = Object.keys(TEAMS);
  const champ = snap.markets?.champion ?? {};
  const raw: Record<string, number> = {};
  const sources = new Set<string>();
  for (const id of ids) {
    const c = champ[id];
    const vals = [c?.kalshi, c?.poly].filter((v): v is number => v != null && v > 0);
    if (c?.kalshi) sources.add("Kalshi");
    if (c?.poly) sources.add("Polymarket");
    raw[id] = vals.length ? vals.reduce((s, v) => s + v, 0) / vals.length : 0;
  }
  const total = Object.values(raw).reduce((s, v) => s + v, 0);
  const r1: { a: string; b: string; slot: Slot; edge: number }[] = [];
  for (const slot of SLOTS.filter((s) => s.round === "R1")) {
    const [a, b] = slot.feeds.map((f) => ("team" in f ? f.team : "")) as [string, string];
    const sp = snap.odds[slot.id]?.spreads[a]?.current;
    if (sp != null) r1.push({ a, b, slot, edge: -sp });
  }
  if (total < 0.5) return { ratings: fallback, title: titleOdds(fallback), source: "power ratings" };
  const target: Record<string, number> = Object.fromEntries(ids.map((id) => [id, Math.max(raw[id] / total, 0.001)]));
  const loss = (r: Record<string, number>) => {
    const t = titleOdds(r);
    let l = 0;
    for (const id of ids) l += Math.log(Math.max(t[id] ?? 1e-6, 1e-6) / target[id]) ** 2 * Math.sqrt(target[id]) * 4;
    for (const g of r1) l += ((r[g.a] - r[g.b] + hfa(g.a, g.b, g.slot) - g.edge) / 3) ** 2;
    return l;
  };
  const r: Record<string, number> = { ...fallback };
  let step = 2;
  let cur = loss(r);
  for (let it = 0; it < 120 && step > 0.01; it++) {
    let improved = false;
    for (const id of ids) {
      for (const d of [step, -step]) {
        r[id] += d;
        const l = loss(r);
        if (l < cur) {
          cur = l;
          improved = true;
          break;
        }
        r[id] -= d;
      }
    }
    if (!improved) step /= 2;
  }
  const mean = ids.reduce((s, id) => s + r[id], 0) / ids.length;
  for (const id of ids) r[id] -= mean;
  return { ratings: r, title: titleOdds(r), source: [...sources].join(" + ") || "markets" };
}
