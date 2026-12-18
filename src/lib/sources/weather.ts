import { getJson } from "./http";
import type { Venue } from "../bracket";

export type Weather = {
  source: "forecast" | "climatology" | "dome";
  tempF: number | null;
  feelsF: number | null;
  /** Feels-like at the kickoff hour; `feelsF` is the midgame sample. */
  kickoffFeelsF?: number | null;
  windMph: number | null;
  precipProb: number | null;
  code: number | null;
  summary: string;
};

const FORECAST = "https://api.open-meteo.com/v1/forecast";
const ARCHIVE = "https://archive-api.open-meteo.com/v1/archive";
const VARS = "temperature_2m,apparent_temperature,precipitation_probability,precipitation,wind_speed_10m,weather_code";

const describe = (code: number | null) => {
  if (code === null) return "";
  if (code === 0) return "Clear";
  if (code <= 3) return "Partly cloudy";
  if (code <= 48) return "Fog";
  if (code <= 57) return "Drizzle";
  if (code <= 67) return "Rain";
  if (code <= 77) return "Snow";
  if (code <= 82) return "Showers";
  if (code <= 86) return "Snow showers";
  return "Thunderstorms";
};

type Hourly = { hourly: Record<string, (number | null)[]> & { time: string[] } };

export async function fetchGameWeather(venue: Venue, kickoffIso: string): Promise<Weather> {
  if (venue.indoor) return { source: "dome", tempF: 72, feelsF: 72, windMph: 0, precipProb: 0, code: null, summary: "Indoors · 72°F" };
  const kickoff = new Date(kickoffIso);
  const mid = new Date(kickoff.getTime() + 90 * 60000);
  const date = mid.toISOString().slice(0, 10);
  const hour = mid.getUTCHours();
  const kickDate = kickoff.toISOString().slice(0, 10);
  const kickHour = kickoff.getUTCHours();
  const horizon = Date.now() + 15 * 86400000;
  const common = `latitude=${venue.lat}&longitude=${venue.lon}&temperature_unit=fahrenheit&wind_speed_unit=mph&timezone=GMT`;

  if (mid.getTime() < horizon) {
    const d = await getJson<Hourly>(`${FORECAST}?${common}&hourly=${VARS}&start_date=${kickDate}&end_date=${date}`);
    const h = d.hourly;
    const at = (t: Date) => h.time.indexOf(`${t.toISOString().slice(0, 13)}:00`);
    const k = at(kickoff);
    const i = at(mid);
    const code = h.weather_code[i] ?? null;
    const w: Weather = {
      source: "forecast",
      tempF: h.temperature_2m[i] ?? null,
      feelsF: h.apparent_temperature[i] ?? null,
      kickoffFeelsF: h.apparent_temperature[k] ?? null,
      windMph: h.wind_speed_10m[i] ?? null,
      precipProb: h.precipitation_probability[i] ?? null,
      code,
      summary: "",
    };
    w.summary = `${describe(code)} · ${Math.round(w.tempF ?? 0)}°F · wind ${Math.round(w.windMph ?? 0)} mph`;
    return w;
  }

  const md = date.slice(5);
  const years = [2021, 2022, 2023, 2024, 2025];
  const results = await Promise.all(
    years.map((y) =>
      getJson<Hourly>(`${ARCHIVE}?${common}&hourly=temperature_2m,apparent_temperature,precipitation,wind_speed_10m&start_date=${y}-${md}&end_date=${y}-${md}`).catch(() => null),
    ),
  );
  const got = results.filter((r): r is Hourly => !!r);
  const avg = (k: string, hr = hour) => {
    const vals = got.map((r) => r.hourly[k][hr]).filter((v): v is number => typeof v === "number");
    return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
  };
  const wet = got.filter((r) => (r.hourly.precipitation[hour] ?? 0) > 0.1).length;
  const w: Weather = {
    source: "climatology",
    tempF: avg("temperature_2m"),
    feelsF: avg("apparent_temperature"),
    kickoffFeelsF: kickDate === date ? avg("apparent_temperature", kickHour) : null,
    windMph: avg("wind_speed_10m"),
    precipProb: got.length ? Math.round((wet / got.length) * 100) : null,
    code: null,
    summary: "",
  };
  w.summary = `Typical · ${Math.round(w.tempF ?? 0)}°F · wind ${Math.round(w.windMph ?? 0)} mph`;
  return w;
}

type Daily = { daily: { temperature_2m_mean: (number | null)[] } };

export async function fetchWinterClimate(lat: number, lon: number): Promise<number | null> {
  const d = await getJson<Daily>(
    `${ARCHIVE}?latitude=${lat}&longitude=${lon}&start_date=2025-12-01&end_date=2026-01-31&daily=temperature_2m_mean&temperature_unit=fahrenheit&timezone=GMT`,
  );
  const vals = d.daily.temperature_2m_mean.filter((v): v is number => typeof v === "number");
  return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
}
