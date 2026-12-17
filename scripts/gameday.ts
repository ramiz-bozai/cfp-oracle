/**
 * Game-day update: records final scores, locks every lens's pick for games that have not kicked off,
 * and writes src/data/ledger.json. Picks for a game are frozen once it kicks off.
 *
 *   npx tsx scripts/gameday.ts [--dry-run] [--skip-sentiment] [--no-lock]
 *
 * Prints a JSON summary (new finals, recaps, locks, standings) on the last line of stdout.
 */
import fs from "node:fs/promises";
import path from "node:path";
import { SLOTS, TEAMS, type Slot } from "../src/lib/bracket";
import { refreshCore, refreshSentiment, type Snapshot } from "../src/lib/data";
import { buildModel } from "../src/lib/engines";
import { MODE_IDS, type ModeId } from "../src/lib/modes";
import { fetchGameStatus, type GameStatus } from "../src/lib/sources/espn";
import { grade, type Final, type Ledger, type LockedPick, type SlotLock } from "../src/lib/ledger";
import { marketProb } from "../src/lib/view";
import { MODES } from "../src/components/theme";

const LEDGER = path.join(__dirname, "../src/data/ledger.json");
const SEED = path.join(__dirname, "../src/data/seed.json");
const LOCK_BUFFER_MS = 5 * 60 * 1000;
const args = new Set(process.argv.slice(2));

const name = (id: string) => TEAMS[id]?.school ?? id;
const pct = (p: number) => `${Math.round(p * 100)}%`;

function participants(slot: Slot, results: Ledger["results"]): [string, string] | null {
  const ids = slot.feeds.map((f) => ("team" in f ? f.team : results[f.winnerOf]?.winner));
  return ids[0] && ids[1] ? [ids[0], ids[1]] : null;
}

function recap(slot: Slot, fin: Final, lock: SlotLock | undefined, ledger: Ledger): string {
  const loser = fin.winner === fin.a ? fin.b : fin.a;
  const [ws, ls] = fin.winner === fin.a ? [fin.scoreA, fin.scoreB] : [fin.scoreB, fin.scoreA];
  if (!lock) return `${name(fin.winner)} beat ${name(loser)} ${ws}–${ls} in the ${slot.label}. No picks were locked before kickoff.`;
  const mkt = fin.winner === lock.a ? lock.market.pA : 1 - lock.market.pA;
  const upset = mkt < 0.5;
  const callers = (set: "anchored" | "free") => MODE_IDS.filter((m) => lock[set][m]?.winner === fin.winner).map((m) => MODES[m].name);
  const anchored = callers("anchored");
  const freeOnly = callers("free").filter((n) => !anchored.includes(n));
  let text = `${name(fin.winner)} ${upset ? "upset" : "beat"} ${name(loser)} ${ws}–${ls} in the ${slot.label}. The market had ${name(fin.winner)} at ${pct(mkt)}.`;
  if (anchored.length === 0) text += ` No lens called it.`;
  else if (anchored.length === MODE_IDS.length) text += ` All ${MODE_IDS.length} lenses called it.`;
  else text += ` ${anchored.length} of ${MODE_IDS.length} lenses called it${anchored.length <= 4 ? `: ${anchored.join(", ")}` : ""}.`;
  if (upset && freeOnly.length) text += ` Unanchored, ${freeOnly.join(", ")} also had it.`;
  const leader = grade(ledger, "anchored").find((r) => r.id !== "market")!;
  text += ` Leaderboard: ${MODES[leader.id as ModeId].name} ${leader.w}-${leader.l}.`;
  return text;
}

async function main() {
  const ledger = JSON.parse(await fs.readFile(LEDGER, "utf8")) as Ledger;
  const now = Date.now();
  const status: Record<string, GameStatus | null> = {};
  await Promise.all(
    SLOTS.map(async (s) => {
      status[s.id] = await fetchGameStatus(s.espnId).catch((e) => {
        console.warn(`status ${s.id} failed:`, e.message);
        return null;
      });
    }),
  );

  const newFinals: string[] = [];
  for (const slot of SLOTS) {
    const st = status[slot.id];
    if (!st || !st.completed || st.state !== "post" || ledger.results[slot.id]) continue;
    const ids = participants(slot, ledger.results);
    const a = ids?.[0] ?? st.teams[0].id;
    const b = ids?.[1] ?? st.teams[1].id;
    const sa = st.teams.find((t) => t.id === a);
    const sb = st.teams.find((t) => t.id === b);
    if (!sa || !sb || sa.score == null || sb.score == null) {
      console.warn(`${slot.id}: ESPN teams ${st.teams.map((t) => t.id)} do not match bracket ${a}/${b}; skipping`);
      continue;
    }
    ledger.results[slot.id] = { a, b, scoreA: sa.score, scoreB: sb.score, winner: sa.score > sb.score ? a : b, finalAt: new Date(now).toISOString() };
    newFinals.push(slot.id);
  }

  const lockable = args.has("--no-lock")
    ? []
    : SLOTS.filter((s) => {
        const st = status[s.id];
        const kick = new Date(st?.date ?? s.kickoff).getTime();
        return st?.state === "pre" && now < kick - LOCK_BUFFER_MS && !!participants(s, ledger.results);
      });

  const locked: string[] = [];
  if (lockable.length) {
    const prev = JSON.parse(await fs.readFile(SEED, "utf8")) as Snapshot;
    let snap = await refreshCore(prev);
    snap = args.has("--skip-sentiment")
      ? { ...snap, sentiment: prev.sentiment, sentimentUpdatedAt: prev.sentimentUpdatedAt }
      : await refreshSentiment(snap).catch((e) => {
          console.warn("sentiment failed:", e.message);
          return { ...snap, sentiment: prev.sentiment, sentimentUpdatedAt: prev.sentimentUpdatedAt };
        });
    const anchored = buildModel(snap, true);
    const free = buildModel(snap, false);
    for (const slot of lockable) {
      const kick = new Date(status[slot.id]?.date ?? slot.kickoff).getTime();
      if (Date.now() >= kick - LOCK_BUFFER_MS) continue;
      const [a, b] = participants(slot, ledger.results)!;
      const pick = (mdl: typeof anchored) =>
        Object.fromEntries(
          MODE_IDS.map((m) => {
            const pA = mdl.engines[m](a, b, slot).pA;
            return [m, { winner: pA >= 0.5 ? a : b, pA: Math.round(pA * 1000) / 1000 }];
          }),
        ) as Record<ModeId, LockedPick>;
      const [mp, source] = marketProb(snap, anchored, a, b, slot.id);
      ledger.picks[slot.id] = { lockedAt: new Date().toISOString(), a, b, market: { pA: Math.round(mp * 1000) / 1000, source }, anchored: pick(anchored), free: pick(free) };
      locked.push(slot.id);
    }
    if (!args.has("--dry-run")) await fs.writeFile(SEED, JSON.stringify(snap, null, 1));
  }

  const recaps = newFinals.map((id) => {
    const slot = SLOTS.find((s) => s.id === id)!;
    const r = { slotId: id, at: new Date(now).toISOString(), text: recap(slot, ledger.results[id], ledger.picks[id], ledger) };
    ledger.recaps.unshift(r);
    return r;
  });

  const changed = newFinals.length > 0 || locked.length > 0;
  if (changed) ledger.updatedAt = new Date().toISOString();
  if (changed && !args.has("--dry-run")) await fs.writeFile(LEDGER, JSON.stringify(ledger, null, 2) + "\n");

  const inProgress = SLOTS.filter((s) => status[s.id]?.state === "in").map((s) => s.id);
  const fmt = (set: "anchored" | "free") => grade(ledger, set).map((r) => `${r.id === "market" ? "Market" : MODES[r.id].name} ${r.w}-${r.l}`);
  console.log(
    JSON.stringify({
      changed,
      newFinals,
      recaps: recaps.map((r) => r.text),
      locked,
      inProgress,
      standings: { anchored: fmt("anchored"), free: fmt("free") },
    }),
  );
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
