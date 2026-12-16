import Sentiment from "sentiment";
import { getJson } from "./http";
import { TEAMS, type Team } from "../bracket";

export type TeamSentiment = { n: number; mean: number; posShare: number; quotes: { pos?: string; neg?: string } };
export type SentimentData = {
  source: "reddit-live" | "reddit-mirror" | "reddit-archive";
  windowStart: string | null;
  windowEnd: string | null;
  teams: Record<string, TeamSentiment>;
};

const CFB_LEXICON: Record<string, number> = {
  fraud: -3, frauds: -3, fraudulent: -3, overrated: -2, underrated: 2, elite: 3, dominant: 3, dominate: 3,
  choke: -3, chokes: -3, choked: -3, choking: -3, soft: -2, washed: -3, cooked: -2, legit: 2, juggernaut: 3,
  sleeper: 1, exposed: -3, trash: -3, mid: -2, goat: 3, natty: 2, frontrunner: 2, cinderella: 2, wagon: 2,
  smoked: 2, rolled: 2, bodied: 2, dogwater: -3, paper: -1, pretender: -3, pretenders: -3, contender: 2, contenders: 2,
  fumble: -1, fumbled: -1, sacked: -1, injured: -2, injury: -2, suspended: -2, collapse: -3, collapsed: -3,
};
const BLOCKLIST = /\b(fuck|shit|bitch|cunt|retard|fag|nigg|whore|slut|dick)/i;
const analyzer = new Sentiment();

type RawComment = { body: string; score: number; created: number };

function excludesOtherSchools(team: Team, body: string) {
  const b = body.toLowerCase();
  if (team.id === "251") return !/texas (tech|a&m|state)/.test(b);
  return true;
}

function cleanQuote(body: string) {
  const s = body.replace(/\s+/g, " ").replace(/\[([^\]]+)\]\([^)]+\)/g, "$1").trim();
  if (s.length < 25 || BLOCKLIST.test(s) || /https?:\/\//.test(s)) return undefined;
  return s.length > 150 ? `${s.slice(0, 147).trimEnd()}…` : s;
}

function score(team: Team, comments: RawComment[]): TeamSentiment {
  let wSum = 0, sSum = 0, pos = 0, n = 0;
  let best: { s: number; q: string } | null = null;
  let worst: { s: number; q: string } | null = null;
  for (const c of comments) {
    if (!excludesOtherSchools(team, c.body)) continue;
    const r = analyzer.analyze(c.body, { extras: CFB_LEXICON });
    const w = 1 + Math.log1p(Math.max(c.score, 0));
    wSum += w;
    sSum += w * r.comparative;
    n++;
    if (r.score > 0) pos++;
    const q = teamRe(team.id).test(c.body) ? cleanQuote(c.body) : undefined;
    if (q && r.score >= 3 && (!best || r.comparative > best.s)) best = { s: r.comparative, q };
    if (q && r.score <= -3 && (!worst || r.comparative < worst.s)) worst = { s: r.comparative, q };
  }
  return { n, mean: wSum ? sSum / wSum : 0, posShare: n ? pos / n : 0, quotes: { pos: best?.q, neg: worst?.q } };
}

async function redditToken(): Promise<string | null> {
  const id = process.env.REDDIT_CLIENT_ID;
  const secret = process.env.REDDIT_CLIENT_SECRET;
  if (!id || !secret) return null;
  const res = await fetch("https://www.reddit.com/api/v1/access_token", {
    method: "POST",
    headers: {
      Authorization: `Basic ${Buffer.from(`${id}:${secret}`).toString("base64")}`,
      "Content-Type": "application/x-www-form-urlencoded",
      "User-Agent": "web:cfp-oracle:v1.0",
    },
    body: "grant_type=client_credentials",
    signal: AbortSignal.timeout(15000),
  });
  if (!res.ok) throw new Error(`reddit token ${res.status}`);
  return ((await res.json()) as { access_token: string }).access_token;
}

type Listing<T> = { data: { children: { kind: string; data: T }[] } };
type Post = { id: string; title: string; selftext: string; score: number; created_utc: number; num_comments: number };
type Cmt = { body?: string; score?: number; created_utc?: number; replies?: Listing<Cmt> | "" };

async function liveComments(token: string, team: Team): Promise<RawComment[]> {
  const h = { Authorization: `Bearer ${token}`, "User-Agent": "web:cfp-oracle:v1.0" };
  const q = encodeURIComponent(`"${team.redditQuery}" OR "${team.school}"`);
  const posts = await getJson<Listing<Post>>(`https://oauth.reddit.com/r/CFB/search?q=${q}&restrict_sr=1&sort=new&t=week&limit=50`, { headers: h });
  const out: RawComment[] = posts.data.children.map((c) => ({ body: `${c.data.title} ${c.data.selftext}`, score: c.data.score, created: c.data.created_utc }));
  const top = [...posts.data.children].sort((a, b) => b.data.num_comments - a.data.num_comments).slice(0, 3);
  const re = new RegExp(`\\b(${team.redditQuery}|${team.school}|${team.mascot})\\b`, "i");
  for (const p of top) {
    const thread = await getJson<[unknown, Listing<Cmt>]>(`https://oauth.reddit.com/r/CFB/comments/${p.data.id}?limit=200&depth=2`, { headers: h }).catch(() => null);
    const walk = (l: Listing<Cmt> | "" | undefined) => {
      if (!l) return;
      for (const c of l.data.children) {
        if (c.kind !== "t1" || !c.data.body) continue;
        if (re.test(c.data.body)) out.push({ body: c.data.body, score: c.data.score ?? 0, created: c.data.created_utc ?? 0 });
        walk(c.data.replies);
      }
    };
    if (thread) walk(thread[1]);
  }
  return out;
}

const PATTERNS: Record<string, string> = {
  "61": "Georgia(?! Tech| State| Southern)|UGA|Dawgs",
  "254": "Utah(?! State| Tech)|Utes",
  "87": "Notre Dame|Fighting Irish",
  "154": "Wake Forest|Demon Deacons|Wake",
  "251": "(?<!North |West |East |UT-?)Texas(?! Tech| A&M| State|-San| Southern)|Longhorns|Arch Manning",
  "2633": "Tennessee(?! Tech| State)|Vols|Volunteers",
  "2390": "Miami(?! \\(OH\\)| \\(Ohio\\)| OH| of Ohio)|Hurricanes|Canes",
  "252": "BYU",
  "84": "Indiana(?! State)|Hoosiers|Cignetti",
  "2641": "Texas Tech|Red Raiders|TTU|Castellanos",
  "2294": "Iowa(?! State)|Hawkeyes",
  "68": "Boise|Broncos",
};
export const teamRe = (id: string) => new RegExp(`\\b(${PATTERNS[id]})\\b`);

const AS = "https://arctic-shift.photon-reddit.com/api";
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
type AsPost = { id: string; title: string; selftext?: string; num_comments: number; created_utc: number; score: number };
type AsComment = { body: string; score: number; created_utc: number };

async function asGet<T>(url: string): Promise<T> {
  let last = "";
  for (let i = 0; i < 4; i++) {
    const d = await getJson<{ data: T | null; error?: string }>(url, { timeoutMs: 45000, retries: 0 }).catch((e: Error) => ({ data: null, error: e.message }));
    if (d.data) return d.data;
    last = d.error ?? "empty";
    await sleep(2500 * (i + 1));
  }
  throw new Error(`arctic-shift: ${last}`);
}

async function mirrorCorpus(days = 7): Promise<Record<string, RawComment[]>> {
  const after = Math.floor(Date.now() / 1000) - days * 86400;
  let before = Math.floor(Date.now() / 1000) + 60;
  const posts: AsPost[] = [];
  for (let page = 0; page < 30; page++) {
    const batch = await asGet<AsPost[]>(`${AS}/posts/search?subreddit=CFB&after=${after}&before=${before}&limit=100&sort=desc`);
    if (!batch.length) break;
    posts.push(...batch);
    before = Math.min(...batch.map((p) => p.created_utc));
    if (batch.length < 100) break;
    await sleep(800);
  }
  const ids = Object.keys(TEAMS);
  const res: Record<string, RawComment[]> = {};
  const threads = new Map<string, AsComment[]>();
  for (const id of ids) {
    const re = teamRe(id);
    const matched = posts.filter((p) => re.test(p.title));
    const out: RawComment[] = matched.map((p) => ({ body: `${p.title} ${p.selftext ?? ""}`, score: p.score, created: p.created_utc }));
    const top = [...matched].filter((p) => p.num_comments > 5).sort((a, b) => b.num_comments - a.num_comments).slice(0, 4);
    for (const p of top) {
      if (!threads.has(p.id)) {
        threads.set(p.id, await asGet<AsComment[]>(`${AS}/comments/search?link_id=${p.id}&limit=100`).catch(() => []));
        await sleep(800);
      }
      const multi = ids.some((o) => o !== id && teamRe(o).test(p.title));
      for (const c of threads.get(p.id)!) {
        if (!multi || re.test(c.body)) out.push({ body: c.body, score: c.score, created: c.created_utc });
      }
    }
    res[id] = out;
  }
  return res;
}

type PullpushResp = { data?: { body: string; score: number; created_utc: number }[] };

async function archiveComments(team: Team): Promise<RawComment[]> {
  const q = encodeURIComponent(team.redditQuery);
  const d = await getJson<PullpushResp>(`https://api.pullpush.io/reddit/search/comment/?subreddit=CFB&q=${q}&size=100`, { timeoutMs: 60000, retries: 2 });
  return (d.data ?? []).map((c) => ({ body: c.body, score: c.score, created: c.created_utc }));
}

export async function fetchSentiment(): Promise<SentimentData> {
  const token = await redditToken().catch(() => null);
  let source: SentimentData["source"] = token ? "reddit-live" : "reddit-mirror";
  let corpus: Record<string, RawComment[]> | null = null;
  if (!token) {
    corpus = await mirrorCorpus().catch((e: Error) => {
      console.warn("mirror failed", e.message);
      return null;
    });
    if (!corpus || Object.values(corpus).every((c) => c.length === 0)) {
      corpus = null;
      source = "reddit-archive";
    }
  }
  const teams: Record<string, TeamSentiment> = {};
  let minT = Infinity, maxT = 0;
  for (const team of Object.values(TEAMS)) {
    const comments = token ? await liveComments(token, team) : corpus ? corpus[team.id] : await archiveComments(team).catch(() => []);
    for (const c of comments) {
      if (c.created) {
        minT = Math.min(minT, c.created);
        maxT = Math.max(maxT, c.created);
      }
    }
    teams[team.id] = score(team, comments);
  }
  const iso = (s: number) => (Number.isFinite(s) && s > 0 ? new Date(s * 1000).toISOString() : null);
  return { source, windowStart: iso(minT), windowEnd: iso(maxT), teams };
}
