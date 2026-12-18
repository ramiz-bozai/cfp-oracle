import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { after } from "next/server";
import { SLOTS, TEAMS } from "./bracket";
import { fetchOdds, fetchSchedule, fetchTeamStats, type GameResult, type Odds, type TeamStats } from "./sources/espn";
import { fetchSentiment, type SentimentData } from "./sources/reddit";
import { fetchMarkets, type Markets } from "./sources/markets";
import { fetchNews, type NewsData } from "./sources/news";
import { fetchGameWeather, fetchWinterClimate, type Weather } from "./sources/weather";
import seed from "../data/seed.json";
import bundledLedger from "../data/ledger.json";
import type { Ledger } from "./ledger";

export type TeamData = { stats: TeamStats; games: GameResult[]; climateF: number | null };
export type Snapshot = {
  updatedAt: string;
  sentimentUpdatedAt: string | null;
  teams: Record<string, TeamData>;
  odds: Record<string, Odds | null>;
  weather: Record<string, Weather>;
  sentiment: SentimentData | null;
  markets: Markets | null;
  news: NewsData | null;
};

const DATA_DIR = process.env.CFP_DATA_DIR || (process.env.VERCEL ? "/tmp/cfp-oracle" : path.join(os.homedir(), ".cfp-oracle"));
const CACHE = path.join(DATA_DIR, "cache.json");
const CORE_TTL = 30 * 60 * 1000;
const SENTIMENT_TTL = 3 * 60 * 60 * 1000;

let current: Snapshot | null = null;
let coreRefresh: Promise<void> | null = null;
let sentimentRefresh: Promise<void> | null = null;

const settle = async <T>(p: Promise<T>, fallback: T, label: string): Promise<T> => {
  try {
    return await p;
  } catch (e) {
    console.warn(`[data] ${label} failed:`, (e as Error).message);
    return fallback;
  }
};

async function persist(s: Snapshot) {
  await fs.mkdir(DATA_DIR, { recursive: true });
  const tmp = `${CACHE}.tmp`;
  await fs.writeFile(tmp, JSON.stringify(s));
  await fs.rename(tmp, CACHE);
}

export async function refreshCore(prev: Snapshot | null): Promise<Snapshot> {
  const teams: Record<string, TeamData> = {};
  await Promise.all(
    Object.values(TEAMS).map(async (t) => {
      const old = prev?.teams[t.id];
      const [stats, games, climateF] = await Promise.all([
        settle(fetchTeamStats(t.id), old?.stats ?? {}, `stats ${t.abbr}`),
        settle(fetchSchedule(t.id), old?.games ?? [], `schedule ${t.abbr}`),
        old?.climateF != null ? Promise.resolve(old.climateF) : settle(fetchWinterClimate(t.home.lat, t.home.lon), null, `climate ${t.abbr}`),
      ]);
      teams[t.id] = { stats, games, climateF };
    }),
  );
  const odds: Snapshot["odds"] = {};
  const weather: Snapshot["weather"] = {};
  const [markets, news] = await Promise.all([
    settle(fetchMarkets(prev?.markets ?? null), prev?.markets ?? null, "markets"),
    settle(fetchNews(prev?.news ?? null), prev?.news ?? null, "news"),
  ]);
  await Promise.all(
    SLOTS.map(async (s) => {
      if (s.round === "R1") odds[s.id] = await settle(fetchOdds(s.espnId), prev?.odds[s.id] ?? null, `odds ${s.id}`);
      const fallback = prev?.weather[s.id] ?? { source: "climatology", tempF: null, feelsF: null, windMph: null, precipProb: null, code: null, summary: "Unavailable" };
      weather[s.id] = await settle(fetchGameWeather(s.venue, s.kickoff), fallback as Weather, `weather ${s.id}`);
    }),
  );
  return {
    updatedAt: new Date().toISOString(),
    sentimentUpdatedAt: prev?.sentimentUpdatedAt ?? null,
    teams,
    odds,
    weather,
    sentiment: prev?.sentiment ?? null,
    markets,
    news,
  };
}

export async function refreshSentiment(prev: Snapshot): Promise<Snapshot> {
  const sentiment = await fetchSentiment();
  return { ...prev, sentiment, sentimentUpdatedAt: new Date().toISOString() };
}

async function load(): Promise<Snapshot> {
  if (current) return current;
  try {
    current = JSON.parse(await fs.readFile(CACHE, "utf8")) as Snapshot;
  } catch {
    current = await remoteSeed();
  }
  return current;
}

const SEED_URL = process.env.CFP_SEED_URL || "https://raw.githubusercontent.com/ramiz-bozai/cfp-oracle/main/src/data/seed.json";

/** Cold start with no local cache (e.g. a fresh serverless instance): prefer the latest snapshot committed by the game-day autopilot. */
async function remoteSeed(): Promise<Snapshot> {
  const local = seed as unknown as Snapshot;
  try {
    const res = await fetch(SEED_URL, { cache: "no-store", signal: AbortSignal.timeout(4000) });
    if (res.ok) {
      const remote = (await res.json()) as Snapshot;
      if ((remote.updatedAt ?? "") > (local.updatedAt ?? "")) return remote;
    }
  } catch (e) {
    console.warn("[data] seed fetch failed:", (e as Error).message);
  }
  return local;
}

function kick() {
  const s = current!;
  const age = Date.now() - new Date(s.updatedAt).getTime();
  if (age > CORE_TTL && !coreRefresh) {
    coreRefresh = refreshCore(s)
      .then(async (next) => {
        current = { ...next, sentiment: current?.sentiment ?? next.sentiment, sentimentUpdatedAt: current?.sentimentUpdatedAt ?? next.sentimentUpdatedAt };
        await persist(current);
      })
      .catch((e) => console.warn("[data] core refresh failed", e))
      .finally(() => (coreRefresh = null));
    after(coreRefresh);
  }
  const sAge = s.sentimentUpdatedAt ? Date.now() - new Date(s.sentimentUpdatedAt).getTime() : Infinity;
  if (sAge > SENTIMENT_TTL && !sentimentRefresh) {
    sentimentRefresh = fetchSentiment()
      .then(async (sentiment) => {
        current = { ...current!, sentiment, sentimentUpdatedAt: new Date().toISOString() };
        await persist(current);
      })
      .catch((e) => console.warn("[data] sentiment refresh failed", e))
      .finally(() => (sentimentRefresh = null));
    after(sentimentRefresh);
  }
}

export async function getSnapshot(): Promise<Snapshot> {
  await load();
  kick();
  return current!;
}

const LEDGER_URL = process.env.CFP_LEDGER_URL || "https://raw.githubusercontent.com/ramiz-bozai/cfp-oracle/main/src/data/ledger.json";
const LEDGER_TTL = 2 * 60 * 1000;
let ledger: { at: number; data: Ledger } | null = null;

const newer = (a: Ledger, b: Ledger) => (a.updatedAt ?? "") >= (b.updatedAt ?? "");

/** Locked picks and final scores. Read live from GitHub so game-day updates show up without a redeploy. */
export async function getLedger(): Promise<Ledger> {
  if (ledger && Date.now() - ledger.at < LEDGER_TTL) return ledger.data;
  const local = bundledLedger as unknown as Ledger;
  let data = ledger?.data ?? local;
  try {
    const res = await fetch(`${LEDGER_URL}?t=${Math.floor(Date.now() / LEDGER_TTL)}`, { cache: "no-store", signal: AbortSignal.timeout(4000) });
    if (res.ok) {
      const remote = (await res.json()) as Ledger;
      data = newer(remote, local) ? remote : local;
    }
  } catch (e) {
    console.warn("[data] ledger fetch failed:", (e as Error).message);
  }
  ledger = { at: Date.now(), data };
  return data;
}
