export type Team = {
  id: string;
  seed: number;
  name: string;
  school: string;
  abbr: string;
  mascot: string;
  conf: string;
  color: string;
  alt: string;
  home: { city: string; lat: number; lon: number; elevFt: number; tz: number };
  redditQuery: string;
};

export type Venue = {
  name: string;
  city: string;
  lat: number;
  lon: number;
  indoor: boolean;
  elevFt: number;
  tz: number;
};

export type Round = "R1" | "QF" | "SF" | "F";
export type Feed = { team: string } | { winnerOf: string };

export type Slot = {
  id: string;
  round: Round;
  label: string;
  espnId: string;
  kickoff: string;
  venue: Venue;
  campusHost?: string;
  feeds: [Feed, Feed];
};

const t = (
  id: string, seed: number, school: string, mascot: string, abbr: string, conf: string,
  color: string, alt: string, home: Team["home"], redditQuery: string,
): Team => ({ id, seed, name: school, school, abbr, mascot, conf, color, alt, home, redditQuery });

export const TEAMS: Record<string, Team> = Object.fromEntries(
  [
    t("61", 1, "Georgia", "Bulldogs", "UGA", "SEC", "#ba0c2f", "#2c2a29", { city: "Athens, GA", lat: 33.95, lon: -83.373, elevFt: 650, tz: -5 }, "UGA"),
    t("254", 2, "Utah", "Utes", "UTAH", "Big 12", "#be0000", "#ffffff", { city: "Salt Lake City, UT", lat: 40.76, lon: -111.849, elevFt: 4650, tz: -7 }, "Utes"),
    t("87", 3, "Notre Dame", "Fighting Irish", "ND", "Independent", "#0c2340", "#c99700", { city: "South Bend, IN", lat: 41.698, lon: -86.234, elevFt: 720, tz: -5 }, "Notre Dame"),
    t("154", 4, "Wake Forest", "Demon Deacons", "WAKE", "ACC", "#9e7e38", "#2c2a29", { city: "Winston-Salem, NC", lat: 36.134, lon: -80.276, elevFt: 970, tz: -5 }, "Wake Forest"),
    t("251", 5, "Texas", "Longhorns", "TEX", "SEC", "#bf5700", "#ffffff", { city: "Austin, TX", lat: 30.284, lon: -97.733, elevFt: 500, tz: -6 }, "Longhorns"),
    t("2633", 6, "Tennessee", "Volunteers", "TENN", "SEC", "#ff8200", "#ffffff", { city: "Knoxville, TN", lat: 35.955, lon: -83.925, elevFt: 890, tz: -5 }, "Vols"),
    t("2390", 7, "Miami", "Hurricanes", "MIA", "ACC", "#f47423", "#005030", { city: "Coral Gables, FL", lat: 25.721, lon: -80.279, elevFt: 10, tz: -5 }, "Canes"),
    t("252", 8, "BYU", "Cougars", "BYU", "Big 12", "#0062b8", "#002e5d", { city: "Provo, UT", lat: 40.258, lon: -111.655, elevFt: 4550, tz: -7 }, "BYU"),
    t("84", 9, "Indiana", "Hoosiers", "IU", "Big Ten", "#990000", "#ffffff", { city: "Bloomington, IN", lat: 39.181, lon: -86.526, elevFt: 770, tz: -5 }, "Hoosiers"),
    t("2641", 10, "Texas Tech", "Red Raiders", "TTU", "Big 12", "#cc0000", "#000000", { city: "Lubbock, TX", lat: 33.591, lon: -101.873, elevFt: 3250, tz: -6 }, "Texas Tech"),
    t("2294", 11, "Iowa", "Hawkeyes", "IOWA", "Big Ten", "#ffcd00", "#000000", { city: "Iowa City, IA", lat: 41.659, lon: -91.551, elevFt: 690, tz: -6 }, "Hawkeyes"),
    t("68", 12, "Boise State", "Broncos", "BSU", "Pac-12", "#0033a0", "#d64309", { city: "Boise, ID", lat: 43.603, lon: -116.196, elevFt: 2730, tz: -7 }, "Boise"),
  ].map((x) => [x.id, x]),
);

export const teamLogo = (id: string) => `https://a.espncdn.com/i/teamlogos/ncaa/500/${id}.png`;

const V = {
  provo: { name: "LaVell Edwards Stadium", city: "Provo, UT", lat: 40.258, lon: -111.655, indoor: false, elevFt: 4550, tz: -7 },
  knox: { name: "Neyland Stadium", city: "Knoxville, TN", lat: 35.955, lon: -83.925, indoor: false, elevFt: 890, tz: -5 },
  austin: { name: "DKR–Texas Memorial Stadium", city: "Austin, TX", lat: 30.284, lon: -97.733, indoor: false, elevFt: 500, tz: -6 },
  hardRock: { name: "Hard Rock Stadium", city: "Miami Gardens, FL", lat: 25.958, lon: -80.239, indoor: false, elevFt: 10, tz: -5 },
  stateFarm: { name: "State Farm Stadium", city: "Glendale, AZ", lat: 33.528, lon: -112.263, indoor: true, elevFt: 1100, tz: -7 },
  att: { name: "AT&T Stadium", city: "Arlington, TX", lat: 32.748, lon: -97.093, indoor: true, elevFt: 600, tz: -6 },
  mbs: { name: "Mercedes-Benz Stadium", city: "Atlanta, GA", lat: 33.755, lon: -84.401, indoor: true, elevFt: 1000, tz: -5 },
  rose: { name: "Rose Bowl", city: "Pasadena, CA", lat: 34.161, lon: -118.168, indoor: false, elevFt: 830, tz: -8 },
  superdome: { name: "Caesars Superdome", city: "New Orleans, LA", lat: 29.951, lon: -90.081, indoor: true, elevFt: 0, tz: -6 },
  allegiant: { name: "Allegiant Stadium", city: "Las Vegas, NV", lat: 36.091, lon: -115.184, indoor: true, elevFt: 2030, tz: -8 },
} satisfies Record<string, Venue>;

export const SLOTS: Slot[] = [
  { id: "R1A", round: "R1", label: "First Round", espnId: "401874295", kickoff: "2026-12-19T01:00:00Z", venue: V.provo, campusHost: "252", feeds: [{ team: "252" }, { team: "84" }] },
  { id: "R1B", round: "R1", label: "First Round", espnId: "401874296", kickoff: "2026-12-19T17:00:00Z", venue: V.knox, campusHost: "2633", feeds: [{ team: "2633" }, { team: "2294" }] },
  { id: "R1C", round: "R1", label: "First Round", espnId: "401874297", kickoff: "2026-12-19T20:30:00Z", venue: V.austin, campusHost: "251", feeds: [{ team: "251" }, { team: "68" }] },
  { id: "R1D", round: "R1", label: "First Round", espnId: "401874298", kickoff: "2026-12-20T00:30:00Z", venue: V.hardRock, campusHost: "2390", feeds: [{ team: "2390" }, { team: "2641" }] },
  { id: "PEACH", round: "QF", label: "Peach Bowl", espnId: "401874342", kickoff: "2027-01-01T21:00:00Z", venue: V.mbs, feeds: [{ team: "61" }, { winnerOf: "R1A" }] },
  { id: "ROSE", round: "QF", label: "Rose Bowl", espnId: "401874321", kickoff: "2027-01-02T01:00:00Z", venue: V.rose, feeds: [{ team: "154" }, { winnerOf: "R1C" }] },
  { id: "COTTON", round: "QF", label: "Cotton Bowl", espnId: "401874320", kickoff: "2027-01-01T17:00:00Z", venue: V.att, feeds: [{ team: "87" }, { winnerOf: "R1B" }] },
  { id: "FIESTA", round: "QF", label: "Fiesta Bowl", espnId: "401874299", kickoff: "2026-12-31T00:30:00Z", venue: V.stateFarm, feeds: [{ team: "254" }, { winnerOf: "R1D" }] },
  { id: "ORANGE", round: "SF", label: "Orange Bowl", espnId: "401874300", kickoff: "2027-01-15T00:30:00Z", venue: V.hardRock, feeds: [{ winnerOf: "PEACH" }, { winnerOf: "ROSE" }] },
  { id: "SUGAR", round: "SF", label: "Sugar Bowl", espnId: "401874301", kickoff: "2027-01-16T00:30:00Z", venue: V.superdome, feeds: [{ winnerOf: "COTTON" }, { winnerOf: "FIESTA" }] },
  { id: "FINAL", round: "F", label: "National Championship", espnId: "401874322", kickoff: "2027-01-26T00:30:00Z", venue: V.allegiant, feeds: [{ winnerOf: "ORANGE" }, { winnerOf: "SUGAR" }] },
];

export const SLOT_BY_ID: Record<string, Slot> = Object.fromEntries(SLOTS.map((s) => [s.id, s]));
