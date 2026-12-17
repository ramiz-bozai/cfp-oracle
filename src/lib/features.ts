import type { GameResult, TeamStats } from "./sources/espn";

export type Features = {
  gp: number;
  wins: number;
  ppg: number;
  papg: number;
  margin: number;
  last4: number;
  pythag: number;
  winPct: number;
  closeW: number;
  closeL: number;
  lastGame: string | null;
  ypp: number;
  ydsAllowedPg: number;
  ypa: number;
  ypc: number;
  passRate: number;
  toPerG: number;
  fumbles: number;
  fumblesLost: number;
  fumblesForced: number;
  fumblesRecovered: number;
  sacksPerG: number;
  third: number;
  marginSd: number;
  bigPlaysPerG: number;
  playsPerG: number;
  fourthAttPerG: number;
  giveawaysPerG: number;
  takeawaysPerG: number;
};

const clamp = (x: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, x));

const sd = (v: number[]) => {
  if (v.length < 2) return 0;
  const m = v.reduce((a, b) => a + b, 0) / v.length;
  return Math.sqrt(v.reduce((a, b) => a + (b - m) ** 2, 0) / (v.length - 1));
};

export function features(stats: TeamStats, games: GameResult[]): Features {
  const g = (k: string) => stats[k] ?? 0;
  const n = games.length || 1;
  const pf = games.reduce((a, x) => a + x.pf, 0);
  const pa = games.reduce((a, x) => a + x.pa, 0);
  const margins = games.map((x) => clamp(x.pf - x.pa, -28, 28));
  const last = margins.slice(-4);
  const wins = games.filter((x) => x.win).length;
  const close = games.filter((x) => Math.abs(x.pf - x.pa) <= 8);
  const gp = g("general.gamesPlayed") || g("passing.teamGamesPlayed") || games.length || 12;
  const passAtt = g("passing.passingAttempts");
  const rushAtt = g("rushing.rushingAttempts");
  const plays = g("passing.totalOffensivePlays") || passAtt + rushAtt || 1;
  const exp = 2.37;
  return {
    gp: games.length,
    wins,
    ppg: pf / n,
    papg: pa / n,
    margin: margins.length ? margins.reduce((a, b) => a + b, 0) / margins.length : 0,
    last4: last.length ? last.reduce((a, b) => a + b, 0) / last.length : 0,
    pythag: pf + pa > 0 ? pf ** exp / (pf ** exp + pa ** exp) : 0.5,
    winPct: wins / n,
    closeW: close.filter((x) => x.win).length,
    closeL: close.filter((x) => !x.win).length,
    lastGame: games.length ? games.map((x) => x.date).sort().at(-1)! : null,
    ypp: g("passing.totalYards") / plays,
    ydsAllowedPg: g("defensive.yardsAllowed") / gp,
    ypa: g("passing.yardsPerPassAttempt"),
    ypc: g("rushing.yardsPerRushAttempt"),
    passRate: passAtt / (passAtt + rushAtt || 1),
    toPerG: g("miscellaneous.turnOverDifferential") / gp,
    fumbles: g("general.fumbles"),
    fumblesLost: g("general.fumblesLost"),
    fumblesForced: g("general.fumblesForced"),
    fumblesRecovered: g("general.fumblesRecovered"),
    sacksPerG: g("defensive.sacks") / gp,
    third: g("miscellaneous.thirdDownConvPct"),
    marginSd: sd(games.map((x) => x.pf - x.pa)),
    bigPlaysPerG: (g("rushing.rushingBigPlays") + g("receiving.receivingBigPlays")) / gp,
    playsPerG: plays / gp,
    fourthAttPerG: g("miscellaneous.fourthDownAttempts") / gp,
    giveawaysPerG: (g("passing.interceptions") + g("general.fumblesLost")) / gp,
    takeawaysPerG: (g("defensiveInterceptions.interceptions") + g("general.fumblesRecovered")) / gp,
  };
}
