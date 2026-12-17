import type { ModeId } from "@/lib/engines";

export type ModeMeta = { name: string; kicker: string; desc: string; method: string; freeMethod: string; accent: string; group: "signal" | "vibe"; record: string; recordNote: string; lab?: boolean };

export const MODES: Record<ModeId, ModeMeta> = {
  smart: {
    name: "Smart Money",
    kicker: "Follow the sharps",
    desc: "Big-money bettors vs. the public, reverse line moves, and Kalshi and Polymarket prices.",
    method: "Vegas or market-implied line + sharp money split + reverse line moves + Kalshi vs. sportsbooks + futures drift",
    freeMethod: "Sharp money split + reverse line moves + Kalshi vs. sportsbooks + futures drift, no line",
    accent: "#34d399",
    group: "signal",
    record: "57.5% ATS",
    recordNote: "Siding with line moves of 1.5+ pts beat the opening line in 50 of 87 bowl and playoff games",
  },
  luck: {
    name: "Luck Regression",
    kicker: "Fade the fortunate",
    desc: "Wins vs. points-based expected wins, one-score records and fumble bounces. Lucky teams come back to earth.",
    method: "Line − 1.5 per lucky win − 0.5 per net one-score win − fumble-recovery luck",
    freeMethod: "Pure luck: −1.5 per lucky win − 0.5 per net one-score win − fumble-recovery luck, no line",
    accent: "#a78bfa",
    group: "signal",
    record: "62.8% SU",
    recordNote: "Ties the closing line on 487 bowl and playoff games; its 41 flips went 20-21",
  },
  rest: {
    name: "Rest vs. Rust",
    kicker: "Rhythm beats rest",
    desc: "Days off, bye-week rust and first-round rhythm. Bye teams are 1-7 in 12-team-era quarterfinals.",
    method: "Line − 0.16 per extra day off − 3 for a quarterfinal bye − 2.2 for 24+ idle days vs. a team in rhythm",
    freeMethod: "Pure rest: −0.16 per extra day off − 3 for a quarterfinal bye − 2.2 for 24+ idle days, no line",
    accent: "#fb923c",
    group: "signal",
    record: "63.8% SU",
    recordNote: "+1.0 pt over the closing line on 487 bowl and playoff games; its 7 flips went 6-1",
  },
  dejavu: {
    name: "Déjà Vu",
    kicker: "History rhymes",
    desc: "Finds the 40 most similar bowl and playoff matchups since 2014 and replays how they ended.",
    method: "Weighted nearest neighbors on line, margin, scoring, yards per play, turnovers, pass rate, rest and Pythagorean record",
    freeMethod: "Nearest neighbors on margin, scoring, yards per play, turnovers, pass rate, rest and Pythagorean record, ignoring the line",
    accent: "#f472b6",
    group: "signal",
    record: "64.7% SU",
    recordNote: "Leave-one-season-out on 487 bowl and playoff games, vs. 62.8% for the closing line",
  },
  distraction: {
    name: "Distraction Index",
    kicker: "Chaos in the building",
    desc: "Coaches leaving, eligibility fights, opt-outs, injuries and portal exits from the last 3 weeks of ESPN news.",
    method: "Line − 0.6 × news distraction score (eligibility 3, coach exit 3, coordinator, opt-out, injury, QB portal 2, portal 1; 7-day half-life)",
    freeMethod: "Pure news: −0.6 × distraction score from the last 3 weeks of ESPN headlines, no line",
    accent: "#f87171",
    group: "signal",
    record: "Untested",
    recordNote: "No historical news archive to backtest against yet",
  },
  chaos: {
    name: "Chaos Lens",
    kicker: "Embrace variance",
    desc: "Underdogs built to blow up games: fourth-down gamblers, clock-killers and wild swings vs. pass-happy, sloppy favorites.",
    method: "Line + 1.5× fitted upset profile (dog 4th-down rate, margin swings, run rate; favorite pass rate, turnovers, tempo) + dogs take 45–50% coin flips",
    freeMethod: "Fitted upset profile only: underdog wins if its variance profile beats the favorite’s, no line",
    accent: "#a3e635",
    group: "signal",
    record: "64.1% SU",
    recordNote: "Out-of-sample on 487 bowl and playoff games: its 114 underdog picks won 51.8%; top-third chaos dogs won 42% vs. 34% expected",
  },
  qb: {
    name: "QB Experience",
    kicker: "Trust the veteran",
    desc: "Career starts for each team's starting quarterback. Seasoned QBs have beaten the spread in the portal era.",
    method: "Line + 1.2 pts per unit of log career-start gap between the starting QBs",
    freeMethod: "Pure QB experience: career-start gap between the starters, no line",
    accent: "#2dd4bf",
    group: "signal",
    record: "54.9% ATS",
    recordNote: "Research Lab, 481 bowl and playoff games held out by season (perm. p = 0.047). Borderline: 4-10 when it overrules Vegas",
    lab: true,
  },
  turmoil: {
    name: "Coaching Turmoil",
    kicker: "Who's on the headset",
    desc: "Head coaches gone or leaving, interims on the sideline, coordinators poached for head jobs before the game.",
    method: "Line − 1.8 pts per turmoil point (interim/new HC 2, lame-duck HC 1, each poached coordinator 1)",
    freeMethod: "Pure turmoil: −1.8 pts per turmoil point, no line",
    accent: "#fb7185",
    group: "signal",
    record: "53.6% ATS",
    recordNote: "Research Lab: 57.5% in its strongest third and 7-4 when it overrules Vegas (perm. p = 0.048)",
    lab: true,
  },
  cold: {
    name: "Kickoff Weather",
    kicker: "Out of their element",
    desc: "How far below its own December normal each team plays. Warm-climate teams fade in cold, windy outdoor games.",
    method: "Line + 0.25 pts per °F of cold-shock gap (December home normal minus kickoff feels-like; 0 indoors)",
    freeMethod: "Pure cold shock: 0.25 pts per °F gap, no line",
    accent: "#a5b4fc",
    group: "signal",
    record: "58.8% ATS",
    recordNote: "Research Lab: in its strongest third (cold outdoor games); 52.2% overall, 19-7 when it overrules Vegas",
    lab: true,
  },
  crowd: {
    name: "Crowd Sentiment",
    kicker: "Wisdom of the mob",
    desc: "r/CFB mood and buzz, plus which way the betting money is moving.",
    method: "Vegas line + line movement ×1.5 + r/CFB sentiment and volume",
    freeMethod: "Line movement ×1.5 + r/CFB sentiment and volume, no line",
    accent: "#e879f9",
    group: "vibe",
    record: "",
    recordNote: "",
  },
  weather: {
    name: "Weather Wizard",
    kicker: "Mother Nature decides",
    desc: "Kickoff forecasts, home-climate toughness, altitude, body clocks and travel.",
    method: "60% baseline strength + cold, heat, wind, rain, dome, altitude, body clock and road miles",
    freeMethod: "Environment only: cold, heat, wind, rain, dome, altitude, body clock and road miles",
    accent: "#38bdf8",
    group: "vibe",
    record: "",
    recordNote: "",
  },
  style: {
    name: "Style Clash",
    kicker: "Matchups over rankings",
    desc: "Run game vs. run defense, passing vs. coverage, trenches and turnovers.",
    method: "Unit-vs-unit matchups from season stats, weighted by how often each team runs or passes",
    freeMethod: "Unit-vs-unit matchups from season stats (never used the line, so unchanged)",
    accent: "#fbbf24",
    group: "vibe",
    record: "",
    recordNote: "",
  },
};

const lum = (hex: string) => {
  const n = parseInt(hex.replace("#", ""), 16);
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

const mix = (hex: string, amt: number) => {
  const n = parseInt(hex.replace("#", ""), 16);
  const ch = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) => Math.round(v + (255 - v) * amt));
  return `#${ch.map((v) => v.toString(16).padStart(2, "0")).join("")}`;
};

export function vivid(color: string, alt: string) {
  if (lum(color) > 0.06) return color;
  if (lum(alt) > 0.12 && lum(alt) < 0.9) return alt;
  return mix(color, 0.4);
}
