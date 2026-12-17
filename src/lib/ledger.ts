import { SLOT_BY_ID, TEAMS } from "./bracket";
import { MODE_IDS, type ModeId } from "./modes";

export type LockedPick = { winner: string; pA: number };
export type SlotLock = {
  lockedAt: string;
  a: string;
  b: string;
  market: { pA: number; source: string };
  anchored: Record<ModeId, LockedPick>;
  free: Record<ModeId, LockedPick>;
};
export type Final = { a: string; b: string; scoreA: number; scoreB: number; winner: string; finalAt: string };
export type Recap = { slotId: string; at: string; text: string };
export type Ledger = { updatedAt: string | null; picks: Record<string, SlotLock>; results: Record<string, Final>; recaps: Recap[] };

export type Standing = { id: ModeId | "market"; w: number; l: number; brier: number | null; upsets: number; called: string[] };
export type Graded = { slotId: string; called: boolean; pWinner: number };

const name = (id: string) => TEAMS[id]?.school ?? id;

/** Probability the locked pick gave the actual winner, oriented to the locked a/b order. */
const pOf = (lock: SlotLock, pA: number, winner: string) => (winner === lock.a ? pA : 1 - pA);

export function grade(ledger: Ledger, set: "anchored" | "free"): Standing[] {
  const rows: Standing[] = [...MODE_IDS, "market" as const].map((id) => ({ id, w: 0, l: 0, brier: null, upsets: 0, called: [] }));
  const sq: Record<string, number[]> = {};
  for (const [slotId, fin] of Object.entries(ledger.results)) {
    const lock = ledger.picks[slotId];
    if (!lock || (lock.a !== fin.a && lock.a !== fin.b)) continue;
    const upset = pOf(lock, lock.market.pA, fin.winner) < 0.5;
    for (const row of rows) {
      const pick = row.id === "market" ? { pA: lock.market.pA, winner: lock.market.pA >= 0.5 ? lock.a : lock.b } : lock[set][row.id];
      if (!pick) continue;
      const p = pOf(lock, pick.pA, fin.winner);
      const hit = pick.winner === fin.winner;
      if (hit) row.w++;
      else row.l++;
      if (hit && upset) {
        row.upsets++;
        row.called.push(`${name(fin.winner)} over ${name(fin.winner === fin.a ? fin.b : fin.a)} (${SLOT_BY_ID[slotId].label})`);
      }
      (sq[row.id] ??= []).push((1 - p) ** 2);
    }
  }
  for (const row of rows) {
    const v = sq[row.id];
    row.brier = v?.length ? v.reduce((s, x) => s + x, 0) / v.length : null;
  }
  return rows.sort((x, y) => y.w - x.w || (x.brier ?? 1) - (y.brier ?? 1) || (x.id === "market" ? 1 : 0) - (y.id === "market" ? 1 : 0));
}

export const actualWinners = (ledger: Ledger) => Object.fromEntries(Object.entries(ledger.results).map(([id, r]) => [id, r.winner]));
