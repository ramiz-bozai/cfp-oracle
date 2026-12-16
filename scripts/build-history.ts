import fs from "node:fs/promises";
import path from "node:path";
import { getJson } from "../src/lib/sources/http";
import { features, type Features } from "../src/lib/features";
import type { GameResult, TeamStats } from "../src/lib/sources/espn";

const SITE = "https://site.api.espn.com/apis/site/v2/sports/football/college-football";
const CORE = "https://sports.core.api.espn.com/v2/sports/football/leagues/college-football";
const FIRST = 2014;
const LAST = 2025;

type Comp = { id: string; homeAway: string; score?: string; team: { id: string; abbreviation: string; location?: string; displayName: string } };
type Ev = { id: string; date: string; competitions: { neutralSite?: boolean; notes?: { headline?: string }[]; status?: { type?: { completed?: boolean } }; competitors: Comp[] }[] };

export type HistTeam = { id: string; abbr: string; name: string; score: number; restDays: number | null; f: Features };
export type HistGame = {
  season: number;
  id: string;
  date: string;
  label: string;
  cfp: string | null;
  neutral: boolean;
  home: HistTeam;
  away: HistTeam;
  spreadOpen: number | null;
  spreadClose: number | null;
};

async function pool<T, R>(items: T[], n: number, fn: (x: T) => Promise<R>): Promise<R[]> {
  const out: R[] = new Array(items.length);
  let i = 0;
  await Promise.all(
    Array.from({ length: n }, async () => {
      while (i < items.length) {
        const k = i++;
        out[k] = await fn(items[k]);
      }
    }),
  );
  return out;
}

const num = (v: unknown) => {
  const n = parseFloat(String(v));
  return Number.isFinite(n) ? n : null;
};

function cfpRound(label: string): string | null {
  if (!/Playoff/i.test(label)) return null;
  if (/First Round/i.test(label)) return "R1";
  if (/Quarterfinal/i.test(label)) return "QF";
  if (/Semifinal/i.test(label)) return "SF";
  if (/Championship/i.test(label)) return "F";
  return null;
}

async function seasonEvents(y: number): Promise<Ev[]> {
  const r = await getJson<{ events?: Ev[] }>(`${SITE}/scoreboard?seasontype=3&week=1&dates=${y}&limit=100&groups=80`, { retries: 3 });
  return r.events ?? [];
}

type SchedResp = { events: { date: string; competitions: { competitors: { homeAway: string; score?: { value?: number }; team: { id: string; abbreviation: string } }[] }[] }[] };

async function schedule(id: string, y: number): Promise<GameResult[]> {
  const d = await getJson<SchedResp>(`${SITE}/teams/${id}/schedule?season=${y}&seasontype=2`, { retries: 3 });
  const games: GameResult[] = [];
  for (const e of d.events) {
    const c = e.competitions[0];
    const me = c.competitors.find((x) => x.team.id === id);
    const opp = c.competitors.find((x) => x.team.id !== id);
    if (!me || !opp || me.score?.value == null || opp.score?.value == null) continue;
    games.push({ date: e.date, opp: opp.team.abbreviation, oppId: opp.team.id, home: me.homeAway === "home", pf: me.score.value, pa: opp.score.value, win: me.score.value > opp.score.value });
  }
  return games;
}

type CoreStats = { splits: { categories: { name: string; stats: { name: string; value?: number }[] }[] } };

async function stats(id: string, y: number): Promise<TeamStats> {
  const d = await getJson<CoreStats>(`${CORE}/seasons/${y}/types/2/teams/${id}/statistics`, { retries: 3 });
  const out: TeamStats = {};
  for (const c of d.splits.categories) for (const s of c.stats) if (typeof s.value === "number") out[`${c.name}.${s.name}`] = s.value;
  return out;
}

type SideOdds = { open?: { pointSpread?: { american?: string } }; close?: { pointSpread?: { american?: string } }; current?: { pointSpread?: { american?: string } } };
type CoreOdds = { items?: { homeTeamOdds?: SideOdds }[] };

async function odds(id: string): Promise<{ open: number | null; close: number | null }> {
  const d = await getJson<CoreOdds>(`${CORE}/events/${id}/competitions/${id}/odds`, { retries: 2 }).catch(() => ({ items: [] }) as CoreOdds);
  for (const it of d.items ?? []) {
    const h = it.homeTeamOdds;
    const close = num(h?.close?.pointSpread?.american ?? h?.current?.pointSpread?.american);
    if (close != null) return { open: num(h?.open?.pointSpread?.american), close };
  }
  return { open: null, close: null };
}

async function main() {
  const games: HistGame[] = [];
  for (let y = FIRST; y <= LAST; y++) {
    const evs = (await seasonEvents(y)).filter((e) => e.competitions[0].competitors.every((c) => c.score != null && c.team.id));
    const teamIds = [...new Set(evs.flatMap((e) => e.competitions[0].competitors.map((c) => c.team.id)))];
    const tdata = new Map<string, { s: TeamStats; g: GameResult[] }>();
    await pool(teamIds, 8, async (id) => {
      const [s, g] = await Promise.all([stats(id, y).catch(() => ({}) as TeamStats), schedule(id, y).catch(() => [] as GameResult[])]);
      tdata.set(id, { s, g });
    });
    const ods = await pool(evs, 8, (e) => odds(e.id));
    evs.forEach((e, i) => {
      const c = e.competitions[0];
      const label = c.notes?.[0]?.headline ?? "";
      const mk = (side: string): HistTeam | null => {
        const comp = c.competitors.find((x) => x.homeAway === side);
        const td = comp && tdata.get(comp.team.id);
        if (!comp || !td || td.g.length < 6 || !Object.keys(td.s).length) return null;
        const prior = td.g.filter((x) => x.date < e.date);
        const f = features(td.s, prior);
        const restDays = f.lastGame ? Math.round((Date.parse(e.date) - Date.parse(f.lastGame)) / 86400000) : null;
        return { id: comp.team.id, abbr: comp.team.abbreviation, name: comp.team.location ?? comp.team.displayName, score: Number(comp.score), restDays, f };
      };
      const home = mk("home");
      const away = mk("away");
      if (!home || !away) return;
      games.push({ season: y, id: e.id, date: e.date, label, cfp: cfpRound(label), neutral: c.neutralSite ?? true, home, away, spreadOpen: ods[i].open, spreadClose: ods[i].close });
    });
    console.log(y, evs.length, "events,", games.filter((g) => g.season === y).length, "kept,", games.filter((g) => g.season === y && g.spreadClose != null).length, "with lines");
  }
  const r = (x: number) => Math.round(x * 1000) / 1000;
  const slim = JSON.stringify(games, (_k, v) => (typeof v === "number" ? r(v) : v));
  await fs.writeFile(path.join(__dirname, "../src/data/history.json"), slim);
  console.log("wrote", games.length, "games");
}
main();
