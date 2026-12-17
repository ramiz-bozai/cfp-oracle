import { getJson } from "./http";

const SITE = "https://site.api.espn.com/apis/site/v2/sports/football/college-football";
const CORE = "https://sports.core.api.espn.com/v2/sports/football/leagues/college-football";

export type GameResult = { date: string; opp: string; oppId: string; home: boolean; pf: number; pa: number; win: boolean };
export type TeamStats = Record<string, number>;
export type Odds = {
  provider: string;
  details: string;
  overUnder: number | null;
  spreads: Record<string, { open: number | null; current: number | null; moneyLine: number | null }>;
  predictor: Record<string, number> | null;
};

const num = (v: unknown): number | null => {
  if (v === null || v === undefined) return null;
  const n = parseFloat(String(v).replace(/,/g, ""));
  return Number.isFinite(n) ? n : null;
};

type StatsResp = { results: { stats: { categories: { name: string; stats: { name: string; value?: number; displayValue?: string }[] }[] } } };

export async function fetchTeamStats(id: string): Promise<TeamStats> {
  const d = await getJson<StatsResp>(`${SITE}/teams/${id}/statistics`);
  const out: TeamStats = {};
  for (const c of d.results.stats.categories) {
    for (const s of c.stats) {
      const v = num(s.value ?? s.displayValue);
      if (v !== null) out[`${c.name}.${s.name}`] = v;
    }
  }
  return out;
}

type SchedResp = {
  events: {
    date: string;
    competitions: {
      status?: { type?: { completed?: boolean } };
      competitors: { homeAway: string; winner?: boolean; score?: { value?: number }; team: { id: string; abbreviation: string } }[];
    }[];
  }[];
};

export async function fetchSchedule(id: string): Promise<GameResult[]> {
  const d = await getJson<SchedResp>(`${SITE}/teams/${id}/schedule?season=2026&seasontype=2`);
  const games: GameResult[] = [];
  for (const e of d.events) {
    const c = e.competitions[0];
    const me = c.competitors.find((x) => x.team.id === id);
    const opp = c.competitors.find((x) => x.team.id !== id);
    if (!me || !opp || me.score?.value === undefined || opp.score?.value === undefined) continue;
    games.push({
      date: e.date,
      opp: opp.team.abbreviation,
      oppId: opp.team.id,
      home: me.homeAway === "home",
      pf: me.score.value,
      pa: opp.score.value,
      win: me.score.value > opp.score.value,
    });
  }
  return games;
}

type SideOdds = {
  moneyLine?: number;
  team?: { $ref?: string };
  open?: { pointSpread?: { american?: string } };
  current?: { pointSpread?: { american?: string } };
};
type CoreOdds = { items: { provider?: { name?: string }; details?: string; overUnder?: number; awayTeamOdds: SideOdds; homeTeamOdds: SideOdds }[] };
type SummaryResp = { predictor?: { homeTeam?: { id: string; gameProjection?: string }; awayTeam?: { id: string; gameProjection?: string } } };

const teamIdFromRef = (ref?: string) => ref?.match(/teams\/(\d+)/)?.[1] ?? "";

export async function fetchOdds(eventId: string): Promise<Odds | null> {
  const [core, summary] = await Promise.all([
    getJson<CoreOdds>(`${CORE}/events/${eventId}/competitions/${eventId}/odds`),
    getJson<SummaryResp>(`${SITE}/summary?event=${eventId}`).catch(() => ({}) as SummaryResp),
  ]);
  const item = core.items?.[0];
  if (!item) return null;
  const spreads: Odds["spreads"] = {};
  for (const side of [item.awayTeamOdds, item.homeTeamOdds]) {
    const id = teamIdFromRef(side.team?.$ref);
    if (!id) continue;
    spreads[id] = {
      open: num(side.open?.pointSpread?.american),
      current: num(side.current?.pointSpread?.american),
      moneyLine: num(side.moneyLine),
    };
  }
  let predictor: Odds["predictor"] = null;
  const p = summary.predictor;
  if (p?.homeTeam?.gameProjection && p.awayTeam?.gameProjection) {
    predictor = { [p.homeTeam.id]: Number(p.homeTeam.gameProjection) / 100, [p.awayTeam.id]: Number(p.awayTeam.gameProjection) / 100 };
  }
  return { provider: item.provider?.name ?? "Sportsbook", details: item.details ?? "", overUnder: item.overUnder ?? null, spreads, predictor };
}

export type GameStatus = { state: "pre" | "in" | "post"; completed: boolean; date: string; detail: string; teams: { id: string; score: number | null; winner: boolean }[] };

type StatusResp = {
  header: {
    competitions: {
      date: string;
      status: { type: { state: "pre" | "in" | "post"; completed: boolean; detail?: string } };
      competitors: { team: { id: string }; score?: string; winner?: boolean }[];
    }[];
  };
};

export async function fetchGameStatus(eventId: string): Promise<GameStatus> {
  const d = await getJson<StatusResp>(`${SITE}/summary?event=${eventId}`);
  const c = d.header.competitions[0];
  return {
    state: c.status.type.state,
    completed: !!c.status.type.completed,
    date: c.date,
    detail: c.status.type.detail ?? "",
    teams: c.competitors.map((x) => ({ id: x.team.id, score: num(x.score), winner: !!x.winner })),
  };
}
