import { SLOTS, TEAMS, type Slot } from "./bracket";
import type { Snapshot } from "./data";
import { features, type Features } from "./features";
import { edgeFromProb, fitMarketRatings, hfa, probFromEdge } from "./marketRatings";
import history from "../data/history.json";
import research from "../data/research.json";

export type Factor = { label: string; detail: string; pts: number; ref?: number };
export type Twin = { title: string; result: string; aSide: string; aWon: boolean; similarity: number };
export type Note = { team: string; title: string; url: string | null; category: string };
type Finish = (a: string, b: string, factors: Factor[], total: number, headline: string) => { edge: number } & Record<string, unknown>;
type Ctx = {
  snap: Snapshot;
  margin: Record<string, number>;
  finish: Finish;
  projectedTotal: (a: string, b: string, slot: Slot) => number;
  anchored: boolean;
};

const clamp = (x: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, x));
const r1 = (x: number) => Math.round(x * 10) / 10;
const name = (id: string) => TEAMS[id].school;
const leader = (pts: number, a: string, b: string) => (pts >= 0 ? a : b);
const other = (id: string, a: string, b: string) => (id === a ? b : a);
const DAY = 86400000;
const fmtSpread = (pts: number, a: string, b: string) => (Math.abs(pts) < 0.25 ? "a pick'em" : `${name(leader(pts, a, b))} by ${r1(Math.abs(pts))}`);

type HistTeam = { id: string; abbr: string; name: string; score: number; restDays: number | null; f: Features };
type HistGame = { season: number; id: string; date: string; label: string; cfp: string | null; home: HistTeam; away: HistTeam; spreadClose: number | null };
const HIST = (history as unknown as HistGame[]).filter((g) => g.spreadClose != null && g.home.restDays != null && g.away.restDays != null);

const KNN_W = [2, 1, 0.5, 0.5, 0.7, 0.7, 0.7, 0.4, 0.3, 0.7];
const KNN_K = 40;
function fingerprint(market: number, fa: Features, fb: Features, restDiff: number) {
  return [market, fa.margin - fb.margin, fa.ppg - fb.ppg, fa.papg - fb.papg, fa.ypp - fb.ypp, fa.ydsAllowedPg - fb.ydsAllowedPg, fa.toPerG - fb.toPerG, fa.passRate - fb.passRate, restDiff, fa.pythag - fb.pythag].map((x) =>
    Number.isFinite(x) ? x : 0,
  );
}
const KNN = (() => {
  const rows: { x: number[]; margin: number; g: HistGame; flipped: boolean }[] = [];
  for (const g of HIST) {
    const x = fingerprint(-g.spreadClose!, g.home.f, g.away.f, g.home.restDays! - g.away.restDays!);
    const m = g.home.score - g.away.score;
    rows.push({ x, margin: m, g, flipped: false }, { x: x.map((v) => -v), margin: -m, g, flipped: true });
  }
  const dims = KNN_W.length;
  const mu = Array.from({ length: dims }, (_, j) => rows.reduce((s, r) => s + r.x[j], 0) / rows.length);
  const sd = Array.from({ length: dims }, (_, j) => Math.sqrt(rows.reduce((s, r) => s + (r.x[j] - mu[j]) ** 2, 0) / rows.length) || 1);
  return { rows, mu, sd };
})();

const titleCase = (s: string) => (s === s.toUpperCase() ? s.toLowerCase().replace(/\b[a-z]/g, (c) => c.toUpperCase()) : s);
function shortLabel(label: string) {
  return titleCase(label)
    .replace(/\s+-\s+.*$/, "")
    .replace(/ Presented by.*$/i, "")
    .replace(/^College Football Playoff /, "CFP ")
    .replace(/^CFP (Quarterfinal|Semifinal) at the /, "CFP $1, ")
    .trim();
}

type ResearchInputs = {
  inputs: { qb: Record<string, { qb: string; starts: number }>; turmoil: Record<string, { score: number; events: string[] }>; cold: Record<string, number> };
  slopes: { qb: number; turmoil: number; cold: number };
};
const LAB = research as unknown as ResearchInputs;

const CHAOS_AMP = 1.5;
const CHAOS = {
  fourth: { coef: 1.211, mu: 1.638, sd: 0.569 },
  swing: { coef: 0.873, mu: 19.785, sd: 4.516 },
  dogPass: { coef: -1.232, mu: 0.446, sd: 0.083 },
  favPass: { coef: 1.324, mu: 0.434, sd: 0.087 },
  favTo: { coef: 0.622, mu: 2.599, sd: 0.545 },
  favPlays: { coef: 0.637, mu: 71.391, sd: 5.921 },
};

export function buildLenses(ctx: Ctx) {
  const { snap, finish, projectedTotal, anchored } = ctx;
  const F: Record<string, Features> = {};
  for (const id of Object.keys(TEAMS)) F[id] = features(snap.teams[id]?.stats ?? {}, snap.teams[id]?.games ?? []);
  const fallback = Object.fromEntries(Object.keys(TEAMS).map((id) => [id, 0.45 * ctx.margin[id]]));
  const market = fitMarketRatings(snap, fallback);

  function base(a: string, b: string, slot: Slot) {
    const o = snap.odds[slot.id];
    const sp = o?.spreads[a]?.current;
    const anchor = (label: string, detail: string, pts: number): Factor & { ref: number } =>
      anchored ? { label, detail, pts, ref: pts } : { label, detail: `Not counted when unanchored. ${detail}`, pts: 0, ref: pts };
    if (slot.round === "R1" && sp != null) return anchor("Vegas line", `${o!.provider}: ${fmtSpread(-sp, a, b)}`, -sp);
    const pts = market.ratings[a] - market.ratings[b] + hfa(a, b, slot);
    return anchor("Market rating", `${market.source} title odds imply ${fmtSpread(pts, a, b)}`, pts);
  }

  function lastGame(id: string, slot: Slot, feedIdx: 0 | 1): number {
    const f = slot.feeds[feedIdx];
    if ("winnerOf" in f) return Date.parse(SLOTS.find((s) => s.id === f.winnerOf)!.kickoff);
    return F[id].lastGame ? Date.parse(F[id].lastGame!) : Date.parse(slot.kickoff) - 21 * DAY;
  }
  const restDays = (id: string, slot: Slot, idx: 0 | 1) => Math.round((Date.parse(slot.kickoff) - lastGame(id, slot, idx)) / DAY);

  function luck(a: string, b: string, slot: Slot) {
    const m = base(a, b, slot);
    const factors: Factor[] = [m];
    const lucky = (id: string) => (F[id].winPct - F[id].pythag) * F[id].gp;
    const la = lucky(a), lb = lucky(b);
    const expW = (id: string) => r1(F[id].pythag * F[id].gp);
    factors.push({
      label: "Lucky wins",
      detail: `${name(a)} ${F[a].wins} wins vs ${expW(a)} expected from points · ${name(b)} ${F[b].wins} vs ${expW(b)}`,
      pts: -1.5 * (la - lb),
    });
    const ca = F[a].closeW - F[a].closeL, cb = F[b].closeW - F[b].closeL;
    factors.push({ label: "One-score games", detail: `${name(a)} ${F[a].closeW}-${F[a].closeL} · ${name(b)} ${F[b].closeW}-${F[b].closeL} in games decided by 8 or fewer`, pts: -0.5 * (ca - cb) });
    const keep = (id: string) => (F[id].fumbles ? F[id].fumbles - F[id].fumblesLost - F[id].fumbles / 2 : 0);
    const pct = (id: string) => (F[id].fumbles ? Math.round((1 - F[id].fumblesLost / F[id].fumbles) * 100) : 50);
    factors.push({ label: "Fumble bounces", detail: `Own fumbles recovered: ${name(a)} ${pct(a)}% · ${name(b)} ${pct(b)}% (long-run norm ≈ 50%)`, pts: -0.4 * (keep(a) - keep(b)) });
    const adj = factors.slice(1).reduce((s, f) => s + f.pts, 0);
    const total = m.pts + adj;
    const pick = leader(total, a, b);
    const luckier = la >= lb ? a : b;
    let headline: string;
    if (pick !== leader(m.ref, a, b)) headline = `Regression alert: ${name(luckier)}'s record is writing checks its point margin can't cash.`;
    else if (Math.abs(la - lb) >= 1 && luckier !== pick) headline = `${name(pick)} is the real deal, and ${name(luckier)} has been living on close calls.`;
    else if (Math.abs(la - lb) >= 1) headline = `${name(pick)} has been lucky, but not lucky enough to lose this one.`;
    else headline = `Nobody's running hot here. ${name(pick)} on merit.`;
    return finish(a, b, factors, projectedTotal(a, b, slot), headline);
  }

  function rest(a: string, b: string, slot: Slot) {
    const m = base(a, b, slot);
    const factors: Factor[] = [m];
    const ra = restDays(a, slot, 0), rb = restDays(b, slot, 1);
    const byeA = slot.round === "QF" && "team" in slot.feeds[0];
    const byeB = slot.round === "QF" && "team" in slot.feeds[1];
    factors.push({ label: "Days off", detail: `${name(a)} ${ra} days since last game · ${name(b)} ${rb} days`, pts: -0.16 * (ra - rb) });
    if (byeA !== byeB) {
      const bye = byeA ? a : b;
      factors.push({ label: "Bye-week rust", detail: `${name(bye)} sat out round one. Bye teams are 1-7 in 12-team-era quarterfinals and 2-6 against the spread`, pts: bye === a ? -3 : 3 });
    } else if ((ra >= 24 && rb <= 17) || (rb >= 24 && ra <= 17)) {
      const rusty = ra > rb ? a : b;
      factors.push({ label: "Rust vs rhythm", detail: `${name(rusty)} has been idle 24+ days against a team that played within ~2 weeks`, pts: rusty === a ? -2.2 : 2.2 });
    }
    const total = factors.reduce((s, f) => s + f.pts, 0);
    const pick = leader(total, a, b);
    const marketFav = leader(m.ref, a, b);
    const rusty = ra >= rb ? a : b;
    let headline: string;
    if (byeA !== byeB && pick !== marketFav) headline = `Rust wins: ${name(other(pick, a, b))} sat ${Math.max(ra, rb)} days while ${name(pick)} stayed sharp.`;
    else if (byeA !== byeB) headline = `${name(pick)} is good enough to shake off ${pick === rusty ? "the rust" : `${name(rusty)}'s layoff edge`}.`;
    else if (Math.abs(ra - rb) >= 5) headline = `${name(pick)}${pick === rusty ? " shakes off the extra time off" : " has the fresher rhythm"}.`;
    else headline = `Even rest, even rhythm. ${name(pick)} on talent.`;
    return finish(a, b, factors, projectedTotal(a, b, slot), headline);
  }

  function smart(a: string, b: string, slot: Slot) {
    const m = base(a, b, slot);
    const factors: Factor[] = [m];
    const g = snap.markets?.games[slot.id];
    const o = snap.odds[slot.id];
    if (slot.round === "R1") {
      const sa = g?.splits?.[a], sb = g?.splits?.[b];
      if (sa && sb) {
        const div = sa.spreadMoney - sa.spreadTickets;
        const sharp = div >= 0 ? a : b;
        const s = sharp === a ? sa : sb;
        factors.push({ label: "Sharp split", detail: `${name(sharp)} draws ${s.spreadTickets}% of spread bets but ${s.spreadMoney}% of the money`, pts: 0.1 * div });
      }
      const open = o?.spreads[a]?.open, cur = o?.spreads[a]?.current;
      if (open != null && cur != null && open !== cur && sa && sb) {
        const move = open - cur;
        const toward = move > 0 ? a : b;
        const publicSide = sa.spreadTickets >= 50 ? a : b;
        const t = toward === a ? sa.spreadTickets : sb.spreadTickets;
        if (toward !== publicSide) factors.push({ label: "Reverse line move", detail: `Line moved ${Math.abs(move)} toward ${name(toward)} even though only ${t}% of bets are on them`, pts: 1.2 * move });
        else factors.push({ label: "Line move", detail: `Line moved ${Math.abs(move)} toward ${name(toward)} with the public (${t}% of bets)`, pts: 0.3 * move });
      }
      const ka = g?.kalshi?.[a], kb = g?.kalshi?.[b];
      const mlA = o?.spreads[a]?.moneyLine, mlB = o?.spreads[b]?.moneyLine;
      if (ka && kb) {
        const pk = ka.price / (ka.price + kb.price);
        if (mlA != null && mlB != null) {
          const imp = (ml: number) => (ml < 0 ? -ml / (-ml + 100) : 100 / (ml + 100));
          const pb = imp(mlA) / (imp(mlA) + imp(mlB));
          factors.push({ label: "Kalshi vs. books", detail: `Kalshi traders: ${name(a)} ${Math.round(pk * 100)}% · sportsbooks (no-vig): ${Math.round(pb * 100)}%`, pts: 0.7 * (edgeFromProb(pk) - edgeFromProb(pb)) });
        }
        if (ka.weekAgo != null && kb.weekAgo != null) {
          const pw = ka.weekAgo / (ka.weekAgo + kb.weekAgo);
          factors.push({ label: "Kalshi drift", detail: `${name(a)} ${Math.round(pw * 100)}% → ${Math.round(pk * 100)}% over the past week`, pts: 0.5 * (edgeFromProb(pk) - edgeFromProb(pw)) });
        }
      }
    } else {
      const flow = (id: string) => {
        const c = snap.markets?.champion[id];
        if (!c) return 0;
        const ks = c.kalshi != null && c.kalshiWeekAgo ? Math.log(Math.max(c.kalshi, 0.005) / Math.max(c.kalshiWeekAgo, 0.005)) : 0;
        const ps = c.poly != null && c.polyWeekChange != null ? Math.log(Math.max(c.poly, 0.005) / Math.max(c.poly - c.polyWeekChange, 0.005)) : 0;
        return (ks + ps) / 2;
      };
      const fa = flow(a), fb = flow(b);
      const pctMove = (x: number) => `${x >= 0 ? "+" : ""}${Math.round((Math.exp(x) - 1) * 100)}%`;
      factors.push({ label: "Futures flow", detail: `Title-odds price this week: ${name(a)} ${pctMove(fa)} · ${name(b)} ${pctMove(fb)}`, pts: clamp(3 * (fa - fb), -3, 3) });
    }
    const adj = factors.slice(1).reduce((s, f) => s + f.pts, 0);
    const total = m.pts + adj;
    const pick = leader(total, a, b);
    const top = factors.slice(1).sort((x, y) => Math.abs(y.pts) - Math.abs(x.pts))[0];
    let headline: string;
    if (pick !== leader(m.ref, a, b)) headline = `Follow the sharps: the smart money flips this to ${name(pick)}.`;
    else if (top && Math.abs(top.pts) >= 0.5 && leader(top.pts, a, b) === pick) headline = `Sharps and markets line up behind ${name(pick)}.`;
    else if (top && Math.abs(top.pts) >= 0.5) headline = `Sharp money leans ${name(other(pick, a, b))}, but not enough to flip it.`;
    else headline = `The money is quiet. ${name(pick)} at the market price.`;
    return finish(a, b, factors, projectedTotal(a, b, slot), headline);
  }

  function dejavu(a: string, b: string, slot: Slot) {
    const m = base(a, b, slot);
    const rd = restDays(a, slot, 0) - restDays(b, slot, 1);
    const x = fingerprint(m.ref, F[a], F[b], rd);
    const W = anchored ? KNN_W : KNN_W.map((w, j) => (j === 0 ? 0 : w));
    const z = x.map((v, j) => ((v - KNN.mu[j]) / KNN.sd[j]) * W[j]);
    const scored = KNN.rows.map((r) => {
      const d = Math.sqrt(r.x.reduce((s, v, j) => s + (((v - KNN.mu[j]) / KNN.sd[j]) * W[j] - z[j]) ** 2, 0));
      return { r, d };
    });
    scored.sort((p, q) => p.d - q.d);
    const nn = scored.slice(0, KNN_K);
    const wSum = nn.reduce((s, n) => s + 1 / (n.d + 0.5), 0);
    const pred = nn.reduce((s, n) => s + n.r.margin / (n.d + 0.5), 0) / wSum;
    const aWins = nn.filter((n) => n.r.margin > 0).length;
    const factors: Factor[] = [
      { label: "Analog consensus", detail: `Weighted average margin of the ${KNN_K} most similar bowl and playoff games since 2014`, pts: pred },
    ];
    const twins: Twin[] = nn.slice(0, 3).map((n) => {
      const g = n.r.g;
      const like = n.r.flipped ? g.away : g.home;
      const vs = n.r.flipped ? g.home : g.away;
      return {
        title: `${g.season} ${shortLabel(g.label)}`,
        result: `${g.home.name} ${g.home.score}, ${g.away.name} ${g.away.score}`,
        aSide: `${like.name} played the ${name(a)} role vs ${vs.name}`,
        aWon: n.r.margin > 0,
        similarity: Math.round(100 / (1 + n.d)),
      };
    });
    const pick = leader(pred, a, b);
    const t0 = nn[0].r;
    const t0Like = t0.flipped ? t0.g.away : t0.g.home;
    const headline = `Closest twin: the ${t0.g.season} ${shortLabel(t0.g.label)}, with ${t0Like.name} as ${name(a)}. ${pick === a ? aWins : KNN_K - aWins} of ${KNN_K} twins side with ${name(pick)}.`;
    const res = finish(a, b, factors, projectedTotal(a, b, slot), headline);
    return { ...res, twins, record: { aWins, n: KNN_K } };
  }

  function distraction(a: string, b: string, slot: Slot) {
    const m = base(a, b, slot);
    const factors: Factor[] = [m];
    const na = snap.news?.[a] ?? { score: 0, items: [] }, nb = snap.news?.[b] ?? { score: 0, items: [] };
    const summary = (id: string, n: typeof na) => {
      if (!n.items.length) return `${name(id)}: quiet`;
      const cats = new Map<string, number>();
      for (const it of n.items) cats.set(it.category, (cats.get(it.category) ?? 0) + 1);
      return `${name(id)}: ${[...cats].map(([c, k]) => `${c.toLowerCase()}${k > 1 ? ` ×${k}` : ""}`).join(", ")}`;
    };
    factors.push({ label: "Off-field noise", detail: `${summary(a, na)} · ${summary(b, nb)}`, pts: clamp(-0.6 * (na.score - nb.score), -6, 6) });
    const notes: Note[] = [...na.items.slice(0, 3).map((i) => ({ ...i, team: a })), ...nb.items.slice(0, 3).map((i) => ({ ...i, team: b }))].map((i) => ({
      team: i.team,
      title: i.title,
      url: i.url,
      category: i.category,
    }));
    const total = factors.reduce((s, f) => s + f.pts, 0);
    const pick = leader(total, a, b);
    const noisy = na.score >= nb.score ? a : b;
    const gap = Math.abs(na.score - nb.score);
    let headline: string;
    if (pick !== leader(m.ref, a, b)) headline = `Chaos tax: ${name(noisy)}'s week of headlines flips it to ${name(pick)}.`;
    else if (gap >= 1.5 && noisy !== pick) headline = `${name(pick)} has the calmer building, and that's enough.`;
    else if (gap >= 1.5) headline = `${name(pick)} is noisy off the field but still the better team.`;
    else headline = `Both locker rooms are quiet. ${name(pick)} on the field.`;
    return { ...finish(a, b, factors, projectedTotal(a, b, slot), headline), notes };
  }

  function chaos(a: string, b: string, slot: Slot) {
    const m = base(a, b, slot);
    const fav = m.ref >= 0 ? a : b;
    const dog = other(fav, a, b);
    const sign = dog === a ? 1 : -1;
    const d = F[dog], f = F[fav];
    const items: { label: string; k: keyof typeof CHAOS; v: number; detail: string }[] = [
      { label: "Fourth-down nerve", k: "fourth", v: d.fourthAttPerG, detail: `${name(dog)} goes for it ${d.fourthAttPerG.toFixed(1)} times a game (FBS bowl-team avg 1.6)` },
      { label: "Wild swings", k: "swing", v: d.marginSd, detail: `${name(dog)}'s game margins swing ±${Math.round(d.marginSd)} pts (avg ±20)` },
      { label: "Shorten the game", k: "dogPass", v: d.passRate, detail: `${name(dog)} runs on ${Math.round((1 - d.passRate) * 100)}% of plays (avg 55%), fewer possessions for the favorite` },
      { label: "Favorite airs it out", k: "favPass", v: f.passRate, detail: `${name(fav)} passes on ${Math.round(f.passRate * 100)}% of plays (avg 43%)` },
      { label: "Turnover roulette", k: "favTo", v: f.giveawaysPerG + f.takeawaysPerG, detail: `${(f.giveawaysPerG + f.takeawaysPerG).toFixed(1)} turnovers per game in ${name(fav)} games (avg 2.6)` },
      { label: "Favorite's tempo", k: "favPlays", v: f.playsPerG, detail: `${name(fav)} runs ${Math.round(f.playsPerG)} plays a game (avg 71)` },
    ];
    const factors: Factor[] = [m];
    for (const it of items) {
      const c = CHAOS[it.k];
      const z = it.v ? clamp((it.v - c.mu) / c.sd, -2.5, 2.5) : 0;
      factors.push({ label: it.label, detail: it.detail, pts: sign * CHAOS_AMP * c.coef * z });
    }
    const shift = sign * factors.slice(1).reduce((s, x) => s + x.pts, 0);
    const total = factors.reduce((s, x) => s + x.pts, 0);
    const pDog = probFromEdge(sign * total);
    if (anchored && pDog >= 0.45 && pDog < 0.5)
      factors.push({ label: "Coin-flip rule", detail: `${name(dog)}'s upset chance is ${Math.round(pDog * 100)}%. Chaos takes every coin flip`, pts: sign * (Math.abs(total) + 0.3) });
    const final = factors.reduce((s, x) => s + x.pts, 0);
    const pick = leader(final, a, b);
    const top = factors.slice(1, 7).filter((x) => Math.sign(x.pts) === sign).sort((x, y) => Math.abs(y.pts) - Math.abs(x.pts))[0];
    let headline: string;
    if (pick === dog) headline = `Chaos pick: ${name(dog)} has the profile that flips games like this${top ? ` (${top.label.toLowerCase()})` : ""}.`;
    else if (shift >= 2) headline = `${name(dog)} is a live dog, but ${name(fav)} should survive the chaos.`;
    else if (shift <= -2) headline = `${name(fav)} is built to smother an upset. No chaos here.`;
    else headline = `Low-variance matchup. ${name(fav)} holds serve.`;
    return finish(a, b, factors, projectedTotal(a, b, slot), headline);
  }

  const byDefault = (id: string) => (anchored ? `${name(id)} at the market price.` : `Coin flip, ${name(id)} by default.`);

  function qb(a: string, b: string, slot: Slot) {
    const m = base(a, b, slot);
    const qa = LAB.inputs.qb[a], qz = LAB.inputs.qb[b];
    const x = Math.log1p(qa.starts) - Math.log1p(qz.starts);
    const factors: Factor[] = [
      m,
      { label: "QB experience", detail: `${qa.qb} (${name(a)}) ${qa.starts} career starts · ${qz.qb} (${name(b)}) ${qz.starts}`, pts: LAB.slopes.qb * x },
    ];
    const total = factors.reduce((s, f) => s + f.pts, 0);
    const pick = leader(total, a, b);
    const vet = x >= 0 ? a : b;
    const v = vet === a ? qa : qz;
    let headline: string;
    if (Math.abs(x) < 0.15) headline = `Even experience under center. ${byDefault(pick)}`;
    else if (pick !== leader(m.ref, a, b)) headline = `Trust the veteran: ${v.qb}'s ${v.starts} starts flip it to ${name(pick)}.`;
    else if (vet === pick) headline = `${name(pick)} has the better team and the more seasoned QB in ${v.qb}.`;
    else headline = `${name(vet)} has the more seasoned QB, but not enough to flip it.`;
    return finish(a, b, factors, projectedTotal(a, b, slot), headline);
  }

  function turmoil(a: string, b: string, slot: Slot) {
    const m = base(a, b, slot);
    const ta = LAB.inputs.turmoil[a], tb = LAB.inputs.turmoil[b];
    const desc = (id: string, t: typeof ta) => `${name(id)}: ${t.events.length ? t.events.join("; ") : "staff intact"}`;
    const factors: Factor[] = [m, { label: "Coaching turmoil", detail: `${desc(a, ta)} · ${desc(b, tb)}`, pts: LAB.slopes.turmoil * (tb.score - ta.score) }];
    const total = factors.reduce((s, f) => s + f.pts, 0);
    const pick = leader(total, a, b);
    const shaken = ta.score >= tb.score ? a : b;
    let headline: string;
    if (ta.score === tb.score) headline = ta.score ? `Both staffs are in flux. ${byDefault(pick)}` : `Both staffs are intact. ${byDefault(pick)}`;
    else if (pick !== leader(m.ref, a, b)) headline = `Staff exodus: ${name(shaken)}'s coaching changes flip it to ${name(pick)}.`;
    else if (shaken === pick) headline = `${name(pick)} is good enough to survive its coaching changes.`;
    else headline = `${name(pick)} has the stable staff, and the better team.`;
    return finish(a, b, factors, projectedTotal(a, b, slot), headline);
  }

  function cold(a: string, b: string, slot: Slot) {
    const m = base(a, b, slot);
    const w = snap.weather[slot.id];
    const feels = w?.kickoffFeelsF ?? w?.feelsF ?? w?.tempF ?? null;
    const indoor = slot.venue.indoor || !w || w.source === "dome" || feels == null;
    const shock = (id: string) => (indoor ? 0 : Math.max(0, LAB.inputs.cold[id] - feels!));
    const sa = shock(a), sb = shock(b);
    const detail = indoor
      ? `Indoors at ${slot.venue.name}: no cold shock for either team`
      : `Feels like ${Math.round(feels!)}°F at kickoff${w!.source === "climatology" ? " (December normal)" : ""}. December at home: ${name(a)} ${Math.round(LAB.inputs.cold[a])}°F, ${name(b)} ${Math.round(LAB.inputs.cold[b])}°F`;
    const factors: Factor[] = [m, { label: "Cold shock", detail, pts: LAB.slopes.cold * (sb - sa) }];
    const total = factors.reduce((s, f) => s + f.pts, 0);
    const pick = leader(total, a, b);
    const shocked = sa >= sb ? a : b;
    const gap = Math.abs(sa - sb);
    let headline: string;
    if (indoor) headline = `Dome game, so the weather is neutral. ${byDefault(pick)}`;
    else if (gap < 1) headline = `Nobody is out of their element. ${byDefault(pick)}`;
    else if (pick !== leader(m.ref, a, b)) headline = `Cold shock: ${name(shocked)} plays ${Math.round(gap)}°F below its winter normal, and that flips it to ${name(pick)}.`;
    else if (shocked === pick) headline = `${name(pick)} is out of its element, but good enough to survive it.`;
    else headline = `${name(other(shocked, a, b))} is used to this, and ${name(shocked)} isn't.`;
    return finish(a, b, factors, projectedTotal(a, b, slot), headline);
  }

  return { lenses: { luck, rest, smart, dejavu, distraction, chaos, qb, turmoil, cold }, market };
}
