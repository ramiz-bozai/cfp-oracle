import { SLOTS, TEAMS, type Slot } from "./bracket";
import type { Snapshot } from "./data";
import { buildLenses, type Note, type Twin } from "./lenses";

import { MODE_IDS, type ModeId } from "./modes";
export { MODE_IDS, type ModeId };
export type Factor = { label: string; detail: string; pts: number; ref?: number };
export type Matchup = {
  a: string; b: string; pA: number; edge: number; scoreA: number; scoreB: number; headline: string; factors: Factor[];
  twins?: Twin[]; record?: { aWins: number; n: number }; notes?: Note[];
};
export type GamePick = Matchup & { slotId: string; winner: string };
export type Advance = { QF: number; SF: number; F: number; Champ: number };
export type ModeResult = { mode: ModeId; games: Record<string, GamePick>; champion: string; odds: Record<string, Advance> };

type Profile = {
  ppg: number; papg: number; margin: number; last4: number; record: string;
  passRate: number; rushRate: number; ypa: number; ypc: number; third: number; toPerG: number;
  sacksPerG: number; frontPerG: number; coveragePerG: number; sacksAllowedPerG: number; penYdsPerG: number;
  climateF: number;
};

const CONF_TIER: Record<string, number> = { SEC: 1, "Big Ten": 1, "Big 12": 0.6, ACC: 0.6, Independent: 0.6 };
const clamp = (x: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, x));
const r1 = (x: number) => Math.round(x * 10) / 10;
const name = (id: string) => TEAMS[id].school;

function erf(x: number) {
  const s = Math.sign(x);
  const a = Math.abs(x);
  const t = 1 / (1 + 0.3275911 * a);
  const y = 1 - ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-a * a);
  return s * y;
}
const SIGMA = 13.5;
const probFromEdge = (edge: number) => 0.5 * (1 + erf(edge / (SIGMA * Math.SQRT2)));

function haversineMi(lat1: number, lon1: number, lat2: number, lon2: number) {
  const R = 3958.8;
  const toR = (d: number) => (d * Math.PI) / 180;
  const dLat = toR(lat2 - lat1);
  const dLon = toR(lon2 - lon1);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(toR(lat1)) * Math.cos(toR(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

function buildProfiles(snap: Snapshot): Record<string, Profile> {
  const out: Record<string, Profile> = {};
  for (const id of Object.keys(TEAMS)) {
    const td = snap.teams[id];
    const s = td?.stats ?? {};
    const games = td?.games ?? [];
    const gp = s["general.gamesPlayed"] || s["passing.teamGamesPlayed"] || games.length || 12;
    const g = (k: string) => s[k] ?? 0;
    const passAtt = g("passing.passingAttempts");
    const rushAtt = g("rushing.rushingAttempts");
    const plays = passAtt + rushAtt || 1;
    const pf = games.reduce((a, x) => a + x.pf, 0);
    const pa = games.reduce((a, x) => a + x.pa, 0);
    const n = games.length || 1;
    const margins = games.map((x) => clamp(x.pf - x.pa, -28, 28));
    const last = margins.slice(-4);
    const wins = games.filter((x) => x.win).length;
    out[id] = {
      ppg: games.length ? pf / n : g("passing.totalPointsPerGame"),
      papg: games.length ? pa / n : 21,
      margin: margins.length ? margins.reduce((a, b) => a + b, 0) / margins.length : 0,
      last4: last.length ? last.reduce((a, b) => a + b, 0) / last.length : 0,
      record: `${wins}-${games.length - wins}`,
      passRate: passAtt / plays,
      rushRate: rushAtt / plays,
      ypa: g("passing.yardsPerPassAttempt"),
      ypc: g("rushing.yardsPerRushAttempt"),
      third: g("miscellaneous.thirdDownConvPct"),
      toPerG: g("miscellaneous.turnOverDifferential") / gp,
      sacksPerG: g("defensive.sacks") / gp,
      frontPerG: (g("defensive.tacklesForLoss") + g("defensive.stuffs")) / gp,
      coveragePerG: (g("defensive.passesDefended") + g("defensiveInterceptions.interceptions")) / gp,
      sacksAllowedPerG: g("passing.sacks") / gp,
      penYdsPerG: g("miscellaneous.totalPenaltyYards") / gp,
      climateF: td?.climateF ?? 50,
    };
  }
  return out;
}

function zScores(profiles: Record<string, Profile>, key: keyof Profile) {
  const ids = Object.keys(profiles);
  const vals = ids.map((id) => profiles[id][key] as number);
  const mean = vals.reduce((a, b) => a + b, 0) / vals.length;
  const sd = Math.sqrt(vals.reduce((a, b) => a + (b - mean) ** 2, 0) / vals.length) || 1;
  return Object.fromEntries(ids.map((id, i) => [id, (vals[i] - mean) / sd])) as Record<string, number>;
}

export function buildModel(snap: Snapshot, anchored = true) {
  const P = buildProfiles(snap);
  const Z = {
    ypc: zScores(P, "ypc"), ypa: zScores(P, "ypa"), front: zScores(P, "frontPerG"), coverage: zScores(P, "coveragePerG"),
    sacks: zScores(P, "sacksPerG"), sacksAllowed: zScores(P, "sacksAllowedPerG"),
  };

  const steam: Record<string, number> = {};
  for (const s of SLOTS.filter((x) => x.round === "R1")) {
    const o = snap.odds[s.id];
    if (!o) continue;
    for (const [id, sp] of Object.entries(o.spreads)) {
      if (sp.open != null && sp.current != null) steam[id] = sp.open - sp.current;
    }
  }

  const sent = snap.sentiment;
  const sentIds = Object.keys(TEAMS).filter((id) => (sent?.teams[id]?.n ?? 0) >= 5);
  const zOf = (vals: Record<string, number>) => {
    const ids = Object.keys(vals);
    if (ids.length < 3) return {} as Record<string, number>;
    const v = ids.map((i) => vals[i]);
    const m = v.reduce((a, b) => a + b, 0) / v.length;
    const sd = Math.sqrt(v.reduce((a, b) => a + (b - m) ** 2, 0) / v.length) || 1;
    return Object.fromEntries(ids.map((i) => [i, (vals[i] - m) / sd])) as Record<string, number>;
  };
  const moodZ = zOf(Object.fromEntries(sentIds.map((id) => [id, sent!.teams[id].mean])));
  const buzzZ = zOf(Object.fromEntries(sentIds.map((id) => [id, Math.log1p(sent!.teams[id].n)])));

  function baseline(a: string, b: string, slot: Slot): { pts: number; detail: string; label: string; ref: number } {
    const raw = rawBaseline(a, b, slot);
    return anchored ? { ...raw, ref: raw.pts } : { ...raw, pts: 0, ref: raw.pts, detail: `Not counted when unanchored. ${raw.detail}` };
  }

  function rawBaseline(a: string, b: string, slot: Slot): { pts: number; detail: string; label: string } {
    const o = snap.odds[slot.id];
    const spA = o?.spreads[a]?.current;
    if (o && spA != null) {
      const fav = spA < 0 ? a : b;
      return { pts: -spA, label: "Vegas line", detail: `${o.provider}: ${name(fav)} -${Math.abs(spA)}` };
    }
    const hfa = slot.campusHost === a ? 3 : slot.campusHost === b ? -3 : 0;
    const pts = 0.45 * (P[a].margin - P[b].margin) + hfa;
    return { pts, label: "Power rating", detail: `Avg margin ${r1(P[a].margin)} vs ${r1(P[b].margin)} (capped at 28/game)` };
  }

  function projectedTotal(a: string, b: string, slot: Slot) {
    const o = snap.odds[slot.id];
    if (o?.overUnder && o.spreads[a] && o.spreads[b]) return o.overUnder;
    return (P[a].ppg + P[b].papg) / 2 + (P[b].ppg + P[a].papg) / 2;
  }

  function finish(a: string, b: string, factors: Factor[], total: number, headline: string): Matchup {
    const edge = factors.reduce((s, f) => s + f.pts, 0);
    const pA = probFromEdge(edge);
    let scoreA = Math.max(3, Math.round(total / 2 + edge / 2));
    let scoreB = Math.max(3, Math.round(total / 2 - edge / 2));
    if (pA >= 0.5 && scoreA <= scoreB) scoreA = scoreB + 3;
    if (pA < 0.5 && scoreB <= scoreA) scoreB = scoreA + 3;
    return { a, b, pA, edge: r1(edge), scoreA, scoreB, headline, factors: factors.map((f) => ({ ...f, pts: r1(f.pts) })) };
  }

  const leader = (pts: number, a: string, b: string) => (pts >= 0 ? a : b);

  function crowd(a: string, b: string, slot: Slot): Matchup {
    const base = baseline(a, b, slot);
    const factors: Factor[] = [{ label: base.label, detail: base.detail, pts: base.pts }];
    const isR1 = slot.round === "R1";
    const sa = steam[a] ?? 0;
    const sb = steam[b] ?? 0;
    const steamPts = isR1 ? 1.5 * sa : 0.75 * (sa - sb);
    if (sa || sb) {
      const mover = (isR1 ? sa : sa - sb) >= 0 ? a : b;
      const moved = isR1 ? Math.abs(sa) : Math.max(Math.abs(sa), Math.abs(sb));
      factors.push({
        label: "Line movement",
        detail: isR1 ? `Money moved ${moved} pts toward ${name(mover)} since open` : `${name(mover)} carried the steam in round one`,
        pts: steamPts,
      });
    }
    if (moodZ[a] !== undefined && moodZ[b] !== undefined) {
      const ta = sent!.teams[a];
      const tb = sent!.teams[b];
      factors.push({
        label: "r/CFB mood",
        detail: `Avg tone ${ta.mean >= 0 ? "+" : ""}${(ta.mean * 100).toFixed(1)} vs ${tb.mean >= 0 ? "+" : ""}${(tb.mean * 100).toFixed(1)} · ${Math.round(ta.posShare * 100)}% vs ${Math.round(tb.posShare * 100)}% positive comments`,
        pts: clamp(2 * (moodZ[a] - moodZ[b]), -5, 5),
      });
      factors.push({ label: "Buzz volume", detail: `${ta.n} vs ${tb.n} comments analyzed`, pts: 1 * (buzzZ[a] - buzzZ[b]) });
    }
    const crowdPts = factors.slice(1).reduce((s, f) => s + f.pts, 0);
    const marketFav = leader(base.ref, a, b);
    const total = base.pts + crowdPts;
    const pick = leader(total, a, b);
    let headline: string;
    if (pick !== marketFav) headline = `Crowd upset: the fans and the money push ${name(pick)} past the favorite.`;
    else if (Math.sign(crowdPts) === Math.sign(base.ref) && Math.abs(crowdPts) > 1) headline = `The money and the mob agree: ${name(pick)}.`;
    else if (Math.abs(crowdPts) > 1) headline = `${name(pick)} holds on, but the crowd is creeping toward ${name(pick === a ? b : a)}.`;
    else headline = `The crowd shrugs and sticks with ${name(pick)}.`;
    return finish(a, b, factors, projectedTotal(a, b, slot), headline);
  }

  function weather(a: string, b: string, slot: Slot): Matchup {
    const base = baseline(a, b, slot);
    const factors: Factor[] = [{ label: `${base.label} (60%)`, detail: base.detail, pts: 0.6 * base.pts }];
    const w = snap.weather[slot.id];
    let totalAdj = 0;
    if (!w || w.source === "dome") {
      const pts = 15 * (P[a].passRate - P[b].passRate) + 0.08 * (P[a].ppg - P[b].ppg);
      const air = P[a].passRate >= P[b].passRate ? a : b;
      factors.push({ label: "Dome speed", detail: `Perfect conditions reward the air game: ${name(air)} throws ${Math.round(P[air].passRate * 100)}% of the time`, pts });
      totalAdj += 3;
    } else {
      const feels = w.feelsF ?? w.tempF ?? 60;
      const cold = clamp((50 - feels) / 15, 0, 2);
      const heat = clamp((feels - 78) / 10, 0, 2);
      if (cold > 0) {
        factors.push({
          label: "Cold front",
          detail: `Feels like ${Math.round(feels)}°F. Winter at home: ${name(a)} ${Math.round(P[a].climateF)}°F, ${name(b)} ${Math.round(P[b].climateF)}°F`,
          pts: (cold * 1.4 * (P[b].climateF - P[a].climateF)) / 10,
        });
        totalAdj -= cold * 3;
      }
      if (heat > 0) {
        factors.push({
          label: "Heat index",
          detail: `Feels like ${Math.round(feels)}°F. Who's used to it: ${name(a)} ${Math.round(P[a].climateF)}°F vs ${name(b)} ${Math.round(P[b].climateF)}°F winters`,
          pts: (heat * 1.4 * (P[a].climateF - P[b].climateF)) / 10,
        });
      }
      const wind = clamp(((w.windMph ?? 0) - 10) / 8, 0, 2);
      const rain = clamp(((w.precipProb ?? 0) - 30) / 40, 0, 1.5);
      if (wind + rain > 0) {
        const pts = (wind + rain) * ((P[a].rushRate - P[b].rushRate) * 25 + (P[a].toPerG - P[b].toPerG) * 1.5);
        const runner = P[a].rushRate >= P[b].rushRate ? a : b;
        const what = [wind > 0 ? `${Math.round(w.windMph ?? 0)} mph wind` : "", rain > 0 ? `${w.precipProb}% rain chance` : ""].filter(Boolean).join(" + ");
        factors.push({ label: "Slop game", detail: `${what} favors the ground game: ${name(runner)} runs ${Math.round(P[runner].rushRate * 100)}%`, pts });
        totalAdj -= wind * 4 + rain * 3;
      }
      if (cold === 0 && heat === 0 && wind + rain === 0) {
        factors.push({ label: "Bluebird day", detail: `${w.summary}. No weather edge either way`, pts: 0 });
      }
    }
    if (slot.venue.elevFt > 3000) {
      const ea = TEAMS[a].home.elevFt;
      const eb = TEAMS[b].home.elevFt;
      factors.push({
        label: "Thin air",
        detail: `${slot.venue.elevFt.toLocaleString()} ft. Home elevation ${name(a)} ${ea.toLocaleString()} ft, ${name(b)} ${eb.toLocaleString()} ft`,
        pts: clamp(((ea - eb) / 1000) * 0.8, -3.5, 3.5),
      });
    }
    const kick = new Date(slot.kickoff);
    const utcH = kick.getUTCHours() + kick.getUTCMinutes() / 60;
    const body = (tz: number) => (utcH + tz + 24) % 24;
    const pen = (h: number) => (h < 12 ? (12 - h) * 0.6 : h >= 22 ? (h - 21) * 0.6 : 0);
    const ha = body(TEAMS[a].home.tz);
    const hb = body(TEAMS[b].home.tz);
    const clockPts = pen(hb) - pen(ha);
    if (Math.abs(clockPts) > 0.05) {
      const tired = clockPts > 0 ? b : a;
      const h = clockPts > 0 ? hb : ha;
      const fmt = (x: number) => `${((Math.floor(x) + 11) % 12) + 1}:${String(Math.round((x % 1) * 60)).padStart(2, "0")} ${x >= 12 ? "pm" : "am"}`;
      factors.push({ label: "Body clock", detail: `Kickoff feels like ${fmt(h)} to ${name(tired)}`, pts: clockPts });
    }
    const miA = haversineMi(TEAMS[a].home.lat, TEAMS[a].home.lon, slot.venue.lat, slot.venue.lon);
    const miB = haversineMi(TEAMS[b].home.lat, TEAMS[b].home.lon, slot.venue.lat, slot.venue.lon);
    const travelPts = clamp(((miB - miA) / 1000) * 0.6, -2, 2);
    if (Math.abs(travelPts) > 0.1) {
      factors.push({ label: "Road miles", detail: `${name(a)} ${Math.round(miA).toLocaleString()} mi vs ${name(b)} ${Math.round(miB).toLocaleString()} mi`, pts: travelPts });
    }
    const env = factors.slice(1).filter((f) => f.label !== "Bluebird day").sort((x, y) => Math.abs(y.pts) - Math.abs(x.pts))[0];
    const total = factors.reduce((s, f) => s + f.pts, 0);
    const pick = leader(total, a, b);
    let headline = `${name(pick)} by default: the elements stay neutral.`;
    if (env && Math.abs(env.pts) >= 0.5) {
      const helped = leader(env.pts, a, b);
      const verbs: Record<string, string> = {
        "Dome speed": "loves the fast indoor track",
        "Cold front": "is built for the cold",
        "Heat index": "won't wilt in the heat",
        "Slop game": "is made for a sloppy grind",
        "Thin air": "breathes easier at altitude",
        "Body clock": "gets the friendlier kickoff time",
        "Road miles": "has the shorter trip",
      };
      headline = helped === pick ? `${name(pick)} ${verbs[env.label] ?? "has the edge"}.` : `${name(helped)} ${verbs[env.label] ?? "has the edge"}, but ${name(pick)} survives it.`;
    }
    return finish(a, b, factors, projectedTotal(a, b, slot) + totalAdj, headline);
  }

  function style(a: string, b: string, slot: Slot): Matchup {
    const A = P[a];
    const B = P[b];
    const factors: Factor[] = [];
    const gA = (Z.ypc[a] - Z.front[b]) * (A.rushRate / 0.5);
    const gB = (Z.ypc[b] - Z.front[a]) * (B.rushRate / 0.5);
    factors.push({ label: "Ground war", detail: `${name(a)} ${r1(A.ypc)} YPC into ${r1(B.frontPerG)} TFL+stuffs/g · ${name(b)} ${r1(B.ypc)} YPC into ${r1(A.frontPerG)}`, pts: 1.8 * (gA - gB) });
    const aA = (Z.ypa[a] - Z.coverage[b]) * (A.passRate / 0.5);
    const aB = (Z.ypa[b] - Z.coverage[a]) * (B.passRate / 0.5);
    factors.push({ label: "Air raid", detail: `${name(a)} ${r1(A.ypa)} YPA vs ${r1(B.coveragePerG)} PD+INT/g · ${name(b)} ${r1(B.ypa)} YPA vs ${r1(A.coveragePerG)}`, pts: 1.8 * (aA - aB) });
    const pressA = Z.sacks[a] + Z.sacksAllowed[b];
    const pressB = Z.sacks[b] + Z.sacksAllowed[a];
    factors.push({ label: "Trench pressure", detail: `Sacks/g ${r1(A.sacksPerG)} vs ${r1(B.sacksPerG)} · allowed ${r1(A.sacksAllowedPerG)} vs ${r1(B.sacksAllowedPerG)}`, pts: 1.2 * (pressA - pressB) });
    factors.push({ label: "Ball security", detail: `Turnover margin/g ${A.toPerG >= 0 ? "+" : ""}${r1(A.toPerG)} vs ${B.toPerG >= 0 ? "+" : ""}${r1(B.toPerG)}`, pts: 2.5 * (A.toPerG - B.toPerG) });
    factors.push({ label: "Money downs", detail: `3rd-down conversion ${r1(A.third)}% vs ${r1(B.third)}%`, pts: 0.12 * (A.third - B.third) });
    factors.push({ label: "Discipline", detail: `Penalty yards/g ${Math.round(A.penYdsPerG)} vs ${Math.round(B.penYdsPerG)}`, pts: (B.penYdsPerG - A.penYdsPerG) / 15 });
    factors.push({ label: "Scoreboard", detail: `Scores ${r1(A.ppg)}, allows ${r1(A.papg)} · vs ${r1(B.ppg)}, ${r1(B.papg)}`, pts: 0.25 * (A.ppg - B.papg - (B.ppg - A.papg)) });
    const tier = (id: string) => CONF_TIER[TEAMS[id].conf] ?? 0;
    if (tier(a) !== tier(b)) factors.push({ label: "Schedule strength", detail: `${TEAMS[a].conf} vs ${TEAMS[b].conf} competition`, pts: 4 * (tier(a) - tier(b)) });
    factors.push({ label: "Form", detail: `Last 4 games avg margin ${r1(A.last4)} vs ${r1(B.last4)}`, pts: 0.08 * (A.last4 - B.last4) });
    if (slot.campusHost) factors.push({ label: "Home crowd", detail: `On campus at ${slot.venue.name}`, pts: slot.campusHost === a ? 3 : -3 });
    const total = factors.reduce((s, f) => s + f.pts, 0);
    const pick = leader(total, a, b);
    const top = factors.filter((f) => leader(f.pts, a, b) === pick && !["Home crowd", "Scoreboard", "Schedule strength"].includes(f.label)).sort((x, y) => Math.abs(y.pts) - Math.abs(x.pts))[0];
    const phr: Record<string, string> = {
      "Ground war": "wins the ground war",
      "Air raid": "wins through the air",
      "Trench pressure": "owns the trenches",
      "Ball security": "wins the turnover battle",
      "Money downs": "wins on third down",
      Discipline: "is the cleaner team",
      Form: "is the hotter team",
    };
    const headline = top ? `${name(pick)} ${phr[top.label] ?? "has the edge"}.` : `${name(pick)} edges a close style matchup.`;
    return finish(a, b, factors, projectedTotal(a, b, slot), headline);
  }

  const margin = Object.fromEntries(Object.keys(P).map((id) => [id, P[id].margin]));
  const { lenses, market } = buildLenses({ snap, margin, finish, projectedTotal, anchored });
  const engines: Record<ModeId, (a: string, b: string, s: Slot) => Matchup> = {
    crowd, weather, style,
    luck: lenses.luck as (a: string, b: string, s: Slot) => Matchup,
    rest: lenses.rest as (a: string, b: string, s: Slot) => Matchup,
    smart: lenses.smart as (a: string, b: string, s: Slot) => Matchup,
    dejavu: lenses.dejavu as (a: string, b: string, s: Slot) => Matchup,
    distraction: lenses.distraction as (a: string, b: string, s: Slot) => Matchup,
    chaos: lenses.chaos as (a: string, b: string, s: Slot) => Matchup,
    qb: lenses.qb as (a: string, b: string, s: Slot) => Matchup,
    turmoil: lenses.turmoil as (a: string, b: string, s: Slot) => Matchup,
    cold: lenses.cold as (a: string, b: string, s: Slot) => Matchup,
  };
  return { engines, profiles: P, market };
}

export function runMode(snap: Snapshot, mode: ModeId, model = buildModel(snap), actual: Record<string, string> = {}): ModeResult {
  const engine = model.engines[mode];
  const cache = new Map<string, Matchup>();
  const match = (a: string, b: string, slot: Slot) => {
    const k = `${slot.id}:${a}:${b}`;
    if (!cache.has(k)) cache.set(k, engine(a, b, slot));
    return cache.get(k)!;
  };

  const games: Record<string, GamePick> = {};
  const winnerOf = (id: string) => games[id].winner;
  for (const slot of SLOTS) {
    const [a, b] = slot.feeds.map((f) => ("team" in f ? f.team : winnerOf(f.winnerOf))) as [string, string];
    const m = match(a, b, slot);
    games[slot.id] = { ...m, slotId: slot.id, winner: actual[slot.id] ?? (m.pA >= 0.5 ? a : b) };
  }

  const dist: Record<string, Record<string, number>> = {};
  const feedDist = (f: Slot["feeds"][number]) => ("team" in f ? { [f.team]: 1 } : dist[f.winnerOf]);
  for (const slot of SLOTS) {
    if (actual[slot.id]) {
      dist[slot.id] = { [actual[slot.id]]: 1 };
      continue;
    }
    const [da, db] = slot.feeds.map(feedDist);
    const out: Record<string, number> = {};
    for (const [a, pa] of Object.entries(da)) {
      for (const [b, pb] of Object.entries(db)) {
        const m = match(a, b, slot);
        out[a] = (out[a] ?? 0) + pa * pb * m.pA;
        out[b] = (out[b] ?? 0) + pa * pb * (1 - m.pA);
      }
    }
    dist[slot.id] = out;
  }
  const odds: Record<string, Advance> = {};
  for (const id of Object.keys(TEAMS)) {
    const r1Slot = SLOTS.find((s) => s.round === "R1" && s.feeds.some((f) => "team" in f && f.team === id));
    const qf = r1Slot ? dist[r1Slot.id][id] ?? 0 : 1;
    const qfSlot = SLOTS.find((s) => s.round === "QF" && s.feeds.some((f) => ("team" in f && f.team === id) || ("winnerOf" in f && f.winnerOf === r1Slot?.id)))!;
    const sf = dist[qfSlot.id][id] ?? 0;
    const sfSlot = SLOTS.find((s) => s.round === "SF" && s.feeds.some((f) => "winnerOf" in f && f.winnerOf === qfSlot.id))!;
    odds[id] = { QF: qf, SF: sf, F: dist[sfSlot.id][id] ?? 0, Champ: dist.FINAL[id] ?? 0 };
  }
  return { mode, games, champion: games.FINAL.winner, odds };
}
