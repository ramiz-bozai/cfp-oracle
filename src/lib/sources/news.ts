import { TEAMS } from "../bracket";
import { getJson } from "./http";
import { teamRe } from "./reddit";

const SITE = "https://site.api.espn.com/apis/site/v2/sports/football/college-football";
const WINDOW_DAYS = 21;
const HALF_LIFE_DAYS = 7;

export type NewsItem = { title: string; url: string | null; published: string; category: string; weight: number };
export type TeamNews = { score: number; items: NewsItem[] };
export type NewsData = Record<string, TeamNews>;

const RULES: { category: string; weight: number; re: RegExp }[] = [
  { category: "Eligibility fight", weight: 3, re: /ineligib|eligibility (fight|ruling|status|battle|case)|injunction|court (order|ruling)|forfeit|suspend|suspension/i },
  { category: "Coach leaving", weight: 3, re: /(next|new) head coach|coaching search|(leaves?|leaving|departs?|bolts?) for|to become .*head coach|accepts? .*job|finaliz\w* .*deal|agree\w* .*(deal|terms)/i },
  { category: "Coordinator change", weight: 2, re: /coordinator/i },
  { category: "Opt-outs", weight: 2, re: /opt(s|ing|ed)? out|opt-out|declares? for|skip(s|ping)? (the )?(bowl|playoff|cfp)/i },
  { category: "Injury", weight: 2, re: /injur|ruled out|out for (the )?(season|playoff|cfp|game)|questionable|torn|surgery|week-to-week|season-ending/i },
  { category: "QB to portal", weight: 2, re: /(qb|quarterback).*(transfer portal|enter\w* (the )?portal)|(transfer portal|portal).*(qb|quarterback)/i },
  { category: "Portal exits", weight: 1, re: /transfer portal|enter\w* (the )?portal/i },
];

const POSITIVE = /re-?signs?|returns? for|returning|contract extension|signs extension|award|finalist|all-america/i;
const CATEGORY_CAP = 2;

type Article = { headline?: string; description?: string; published?: string; links?: { web?: { href?: string } } };

export async function fetchTeamNews(id: string, now = Date.now()): Promise<TeamNews> {
  const d = await getJson<{ articles?: Article[] }>(`${SITE}/news?team=${id}&limit=50`);
  const re = teamRe(id);
  const seen = new Set<string>();
  const items: NewsItem[] = [];
  for (const a of d.articles ?? []) {
    const title = a.headline?.trim();
    if (!title || !a.published || seen.has(title)) continue;
    const ageDays = (now - Date.parse(a.published)) / 86400000;
    if (ageDays > WINDOW_DAYS || ageDays < -1) continue;
    const text = `${title}. ${a.description ?? ""}`;
    const aboutOther = Object.keys(TEAMS).some((o) => o !== id && teamRe(o).test(title));
    if (!re.test(title) && (aboutOther || !re.test(text))) continue;
    if (POSITIVE.test(title)) continue;
    const rule = RULES.find((r) => r.re.test(text));
    if (!rule) continue;
    seen.add(title);
    items.push({ title, url: a.links?.web?.href ?? null, published: a.published, category: rule.category, weight: rule.weight * 0.5 ** (Math.max(ageDays, 0) / HALF_LIFE_DAYS) });
  }
  items.sort((x, y) => y.weight - x.weight);
  const byCat = new Map<string, number>();
  for (const it of items) byCat.set(it.category, (byCat.get(it.category) ?? 0) + it.weight);
  let score = 0;
  for (const [cat, w] of byCat) score += Math.min(w, CATEGORY_CAP * RULES.find((r) => r.category === cat)!.weight);
  return { score, items: items.slice(0, 8) };
}

export async function fetchNews(prev: NewsData | null): Promise<NewsData> {
  const out: NewsData = {};
  await Promise.all(
    Object.keys(TEAMS).map(async (id) => {
      out[id] = await fetchTeamNews(id).catch((e: Error) => {
        console.warn(`[news] ${id} failed:`, e.message);
        return prev?.[id] ?? { score: 0, items: [] };
      });
    }),
  );
  return out;
}
