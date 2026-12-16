import { SLOTS, TEAMS } from "../bracket";
import { getJson } from "./http";

const KALSHI = "https://api.elections.kalshi.com/trade-api/v2";
const POLY = "https://gamma-api.polymarket.com";
const ACTION = "https://api.actionnetwork.com/web/v2/scoreboard/ncaaf";
const CHAMP_EVENT = "KXNCAAF-27";
const POLY_SLUG = "ncaa-football-2026-national-champion";

export type KalshiSide = { price: number; weekAgo: number | null; volume: number };
export type Split = { spread: number | null; spreadTickets: number; spreadMoney: number; mlTickets: number; mlMoney: number };
export type ChampionMarket = { kalshi: number | null; kalshiWeekAgo: number | null; poly: number | null; polyWeekChange: number | null };
export type Markets = {
  games: Record<string, { kalshi: Record<string, KalshiSide> | null; splits: Record<string, Split> | null }>;
  champion: Record<string, ChampionMarket>;
};

const ALIASES: Record<string, string[]> = {
  "2390": ["Miami (FL)", "Miami"],
  "68": ["Boise St.", "Boise State", "Boise St"],
};
const norm = (s: string) => s.toLowerCase().replace(/[^a-z]/g, "");
export function teamByName(n: string): string | null {
  const k = norm(n);
  for (const t of Object.values(TEAMS)) {
    const names = [t.school, `${t.school} ${t.mascot}`, ...(ALIASES[t.id] ?? [])];
    if (names.some((x) => norm(x) === k)) return t.id;
  }
  return null;
}

const dollars = (v: unknown) => {
  const n = parseFloat(String(v));
  return Number.isFinite(n) ? n : null;
};

type KMarket = { ticker: string; yes_sub_title: string; last_price_dollars?: string; volume_fp?: string };
type Candle = { price: { close_dollars?: string; open_dollars?: string } };

async function weekAgo(series: string, ticker: string): Promise<number | null> {
  const end = Math.floor(Date.now() / 1000);
  const d = await getJson<{ candlesticks: Candle[] }>(
    `${KALSHI}/series/${series}/markets/${ticker}/candlesticks?start_ts=${end - 8 * 86400}&end_ts=${end}&period_interval=1440`,
  ).catch(() => ({ candlesticks: [] }));
  for (const c of d.candlesticks) {
    const p = dollars(c.price.close_dollars ?? c.price.open_dollars);
    if (p != null) return p;
  }
  return null;
}

async function kalshiSides(series: string, eventTicker: string): Promise<Record<string, KalshiSide>> {
  const d = await getJson<{ markets: KMarket[] }>(`${KALSHI}/markets?event_ticker=${eventTicker}&limit=200`);
  const out: Record<string, KalshiSide> = {};
  await Promise.all(
    d.markets.map(async (m) => {
      const id = teamByName(m.yes_sub_title);
      const price = dollars(m.last_price_dollars);
      if (!id || price == null) return;
      out[id] = { price, weekAgo: await weekAgo(series, m.ticker), volume: dollars(m.volume_fp) ?? 0 };
    }),
  );
  return out;
}

async function kalshiGames(): Promise<Record<string, Record<string, KalshiSide>>> {
  const events: { event_ticker: string; title: string }[] = [];
  let cursor = "";
  for (let i = 0; i < 5; i++) {
    const d = await getJson<{ events: { event_ticker: string; title: string }[]; cursor?: string }>(
      `${KALSHI}/events?series_ticker=KXNCAAFGAME&status=open&limit=200${cursor ? `&cursor=${cursor}` : ""}`,
    );
    events.push(...d.events);
    if (!d.cursor) break;
    cursor = d.cursor;
  }
  const out: Record<string, Record<string, KalshiSide>> = {};
  for (const slot of SLOTS.filter((s) => s.round === "R1")) {
    const ids = slot.feeds.map((f) => ("team" in f ? f.team : ""));
    const ev = events.find((e) => {
      const names = e.title.split(/\s+vs\.?\s+/i).map(teamByName);
      return names.length === 2 && ids.every((id) => names.includes(id));
    });
    if (ev) out[slot.id] = await kalshiSides("KXNCAAFGAME", ev.event_ticker);
  }
  return out;
}

type AnOutcome = { side: string; team_id: number; value: number; bet_info?: { tickets?: { percent?: number }; money?: { percent?: number } } | null };
type AnGame = { teams: { id: number; display_name: string }[]; markets: Record<string, { event?: { spread?: AnOutcome[]; moneyline?: AnOutcome[] } }> };

const etDate = (iso: string) => new Date(new Date(iso).getTime() - 5 * 3600000).toISOString().slice(0, 10).replace(/-/g, "");

async function splits(): Promise<Record<string, Record<string, Split>>> {
  const r1 = SLOTS.filter((s) => s.round === "R1");
  const dates = [...new Set(r1.map((s) => etDate(s.kickoff)))];
  const games: AnGame[] = [];
  for (const d of dates) {
    const r = await getJson<{ games: AnGame[] }>(`${ACTION}?bookIds=15,30&date=${d}&periods=event`, { headers: { "User-Agent": "Mozilla/5.0" } });
    games.push(...r.games);
  }
  const out: Record<string, Record<string, Split>> = {};
  for (const slot of r1) {
    const ids = slot.feeds.map((f) => ("team" in f ? f.team : ""));
    const g = games.find((x) => {
      const names = x.teams.map((t) => teamByName(t.display_name));
      return ids.every((id) => names.includes(id));
    });
    const ev = g?.markets["15"]?.event;
    if (!g || !ev?.spread?.length) continue;
    const side: Record<string, Split> = {};
    for (const t of g.teams) {
      const id = teamByName(t.display_name);
      const sp = ev.spread.find((o) => o.team_id === t.id);
      const ml = ev.moneyline?.find((o) => o.team_id === t.id);
      if (!id || !sp?.bet_info) continue;
      side[id] = {
        spread: sp.value ?? null,
        spreadTickets: sp.bet_info.tickets?.percent ?? 50,
        spreadMoney: sp.bet_info.money?.percent ?? 50,
        mlTickets: ml?.bet_info?.tickets?.percent ?? 50,
        mlMoney: ml?.bet_info?.money?.percent ?? 50,
      };
    }
    if (Object.keys(side).length === 2) out[slot.id] = side;
  }
  return out;
}

type PolyMarket = { groupItemTitle?: string; outcomePrices?: string; lastTradePrice?: number; oneWeekPriceChange?: number; closed?: boolean };

async function polyChampion(): Promise<Record<string, { price: number; weekChange: number | null }>> {
  const d = await getJson<{ markets: PolyMarket[] }[]>(`${POLY}/events?slug=${POLY_SLUG}`);
  const out: Record<string, { price: number; weekChange: number | null }> = {};
  for (const m of d[0]?.markets ?? []) {
    const id = m.groupItemTitle ? teamByName(m.groupItemTitle) : null;
    if (!id || m.closed) continue;
    const yes = m.outcomePrices ? dollars(JSON.parse(m.outcomePrices)[0]) : null;
    const price = yes ?? m.lastTradePrice ?? null;
    if (price != null) out[id] = { price, weekChange: m.oneWeekPriceChange ?? null };
  }
  return out;
}

export async function fetchMarkets(prev: Markets | null): Promise<Markets> {
  const keep = <T>(label: string, fallback: T) => (e: Error) => {
    console.warn(`[markets] ${label} failed:`, e.message);
    return fallback;
  };
  const [kg, sp, kc, pc] = await Promise.all([
    kalshiGames().catch(keep("kalshi games", null)),
    splits().catch(keep("splits", null)),
    kalshiSides("KXNCAAF", CHAMP_EVENT).catch(keep("kalshi champion", null)),
    polyChampion().catch(keep("polymarket", null)),
  ]);
  const games: Markets["games"] = {};
  for (const slot of SLOTS.filter((s) => s.round === "R1")) {
    games[slot.id] = {
      kalshi: kg?.[slot.id] ?? prev?.games[slot.id]?.kalshi ?? null,
      splits: sp?.[slot.id] ?? prev?.games[slot.id]?.splits ?? null,
    };
  }
  const champion: Markets["champion"] = {};
  for (const id of Object.keys(TEAMS)) {
    const old = prev?.champion[id];
    champion[id] = {
      kalshi: kc ? (kc[id]?.price ?? null) : (old?.kalshi ?? null),
      kalshiWeekAgo: kc ? (kc[id]?.weekAgo ?? null) : (old?.kalshiWeekAgo ?? null),
      poly: pc ? (pc[id]?.price ?? null) : (old?.poly ?? null),
      polyWeekChange: pc ? (pc[id]?.weekChange ?? null) : (old?.polyWeekChange ?? null),
    };
  }
  return { games, champion };
}
