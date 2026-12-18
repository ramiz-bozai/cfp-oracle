"use client";

import { AnimatePresence, motion } from "framer-motion";
import Link from "next/link";
import { useMemo, useState } from "react";
import type { GamePick } from "@/lib/engines";
import type { Final, LockedPick } from "@/lib/ledger";
import { MODE_IDS, type ModeId } from "@/lib/modes";
import type { ViewData, ViewSlot, ViewTeam } from "@/lib/view";
import GameDrawer from "./GameDrawer";
import { ModeIcon, TrophyIcon } from "./icons";
import { MODES, vivid } from "./theme";

const LEFT = { r1: ["R1A", "R1C"], qf: ["PEACH", "ROSE"], sf: ["ORANGE"] };
const RIGHT = { r1: ["R1B", "R1D"], qf: ["COTTON", "FIESTA"], sf: ["SUGAR"] };
const ROUND_DELAY: Record<string, number> = { R1: 0, QF: 0.55, SF: 1.1, F: 1.65 };
const SESSION_URL = "https://app.devin.ai/sessions/d44c1c18c23e47cc8b00bbbec6431a8a";

const pct = (p: number) => `${Math.round(p * 100)}%`;
const timeAgo = (iso: string | null) => {
  if (!iso) return "never";
  const m = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (m < 1) return "just now";
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  return h < 48 ? `${h} hr ago` : `${Math.round(h / 24)} days ago`;
};
const kickoffLabel = (iso: string) =>
  new Date(iso).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: "America/New_York" }) + " ET";

export default function OracleApp({ data, initialMode }: { data: ViewData; initialMode?: ModeId }) {
  const [mode, setMode] = useState<ModeId>(initialMode ?? "smart");
  const [openSlot, setOpenSlot] = useState<string | null>(null);
  const [runId, setRunId] = useState(0);
  const [edgeScope, setEdgeScope] = useState<"all" | "mode">("all");
  const [free, setFree] = useState(false);
  const set = free ? data.free : data;
  const result = set.results[mode];
  const meta = MODES[mode];
  const { results: finals, picks: locks, recaps } = data.ledger;
  const nFinal = Object.keys(finals).length;
  const lockOf = (id: string) => locks[id]?.[free ? "free" : "anchored"][mode];
  const nextUp = data.slots.find((s) => !finals[s.id]);
  const slotById = useMemo(() => Object.fromEntries(data.slots.map((s) => [s.id, s])), [data.slots]);

  const choose = (m: ModeId) => {
    setMode(m);
    setRunId((x) => x + 1);
  };
  const toggleFree = (v: boolean) => {
    setFree(v);
    setRunId((x) => x + 1);
  };

  const topEdges = useMemo(() => {
    if (edgeScope === "mode") return set.edges.filter((e) => e.mode === mode).slice(0, 6);
    const perMode: Record<string, number> = {};
    return set.edges
      .filter((e) => {
        perMode[e.mode] = (perMode[e.mode] ?? 0) + 1;
        return perMode[e.mode] <= 2;
      })
      .slice(0, 6);
  }, [set.edges, edgeScope, mode]);

  const champ = data.teams[result.champion];
  const final = result.games.FINAL;
  const ranked = Object.values(data.teams).sort((a, b) => result.odds[b.id].Champ - result.odds[a.id].Champ);
  const maxChamp = result.odds[ranked[0].id].Champ || 1;

  const card = (id: string, side: "left" | "right" | "center") => (
    <GameCard
      key={`${runId}-${id}`}
      slot={slotById[id]}
      game={result.games[id]}
      teams={data.teams}
      side={side}
      accent={meta.accent}
      final={finals[id]}
      lock={lockOf(id)}
      onOpen={() => setOpenSlot(id)}
    />
  );

  return (
    <main className="shell" style={{ ["--mode" as string]: meta.accent }}>
      <div className="backdrop" aria-hidden />
      <header className="hero">
        <div className="eyebrow">2026–27 College Football Playoff · 12 teams · 11 games</div>
        <h1 className="title">
          The <span>Oracle</span>
        </h1>
        <p className="subtitle">The bracket is set. Pick a lens and watch it fill itself out.</p>
        <Link href="/lab" className="lab-link">
          <span className="lab-link-dot" aria-hidden /> Research Lab: 15 lenses tested by 15 Devins →
        </Link>
      </header>

      <section className="modes" aria-label="Prediction modes">
        <div className={`anchor-bar ${free ? "free" : ""}`}>
          <div className="anchor-toggle" role="tablist" aria-label="Vegas anchor">
            <button className={free ? "" : "on"} onClick={() => toggleFree(false)} aria-pressed={!free}>
              Anchored to Vegas
            </button>
            <button className={free ? "on" : ""} onClick={() => toggleFree(true)} aria-pressed={free}>
              Unanchored
            </button>
          </div>
          <p>
            {free
              ? "Vegas line removed. Every lens picks on its own signal alone: bolder calls, not backtested, less accurate."
              : "Each signal lens starts from the betting line and adjusts it. Accurate, but they mostly agree with Vegas."}
          </p>
        </div>
        {(["signal", "vibe"] as const).map((grp) => (
          <div key={grp} className={`mode-group ${grp}`}>
            <div className="group-label">
              <span>{grp === "signal" ? "Signal lenses" : "Vibe lenses"}</span>
              <em>{grp === "signal" ? "Real-world predictive signals, with track records from 487 bowl and playoff games since 2014" : "Fun, data-driven, not backtested"}</em>
            </div>
            <div className="mode-grid">
              {MODE_IDS.filter((m) => MODES[m].group === grp).map((m) => {
                const mm = MODES[m];
                const c = data.teams[set.results[m].champion];
                const active = m === mode;
                const dist = set.distance[m];
                const live = set.standings.find((r) => r.id === m)!;
                return (
                  <button key={m} className={`mode ${active ? "active" : ""}`} style={{ ["--accent" as string]: mm.accent }} onClick={() => choose(m)} aria-pressed={active}>
                    <div className="mode-top">
                      <span className="mode-icon">
                        <ModeIcon mode={m} />
                      </span>
                      <span className="mode-kicker">{mm.kicker}</span>
                      {mm.lab && nFinal === 0 && <span className="mode-new" title="Added from the Research Lab">New</span>}
                      {nFinal > 0 && (
                        <span className="mode-live" title="Live record in this year's playoff">
                          {live.w}-{live.l}
                        </span>
                      )}
                    </div>
                    <div className="mode-name">{mm.name}</div>
                    <p className="mode-desc">{mm.desc}</p>
                    {mm.record && (
                      <div className={`mode-record ${mm.record === "Untested" || free ? "untested" : ""}`} title={free ? "Track records are for the anchored version" : mm.recordNote}>
                        <span>Track record</span>
                        <b>{free ? "Not backtested" : mm.record}</b>
                      </div>
                    )}
                    <div className="vegas-meter" title={`Average gap from market win odds across this bracket: ${Math.round(dist.gap * 100)} pts`}>
                      <span>Distance from Vegas</span>
                      <i>
                        <motion.u initial={false} animate={{ width: `${Math.min(100, (dist.gap / 0.3) * 100)}%` }} transition={{ duration: 0.6 }} />
                      </i>
                      <b>
                        {Math.round(dist.gap * 100)} pts · {dist.flips} flip{dist.flips === 1 ? "" : "s"}
                      </b>
                    </div>
                    <div className="mode-pick">
                      <span>Champion</span>
                      <img src={c.logo} alt="" width={22} height={22} />
                      <strong>{c.school}</strong>
                      <em>{pct(set.results[m].odds[c.id].Champ)}</em>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </section>

      <section className="bracket-wrap">
        <div className="bracket-head">
          <div>
            <div className="bracket-mode" style={{ color: meta.accent }}>
              {meta.name}
            </div>
            <div className="bracket-sub">{free ? meta.freeMethod : meta.method}</div>
            {!free && meta.recordNote && (
              <div className="bracket-record">
                <b>{meta.record}</b> {meta.recordNote}
              </div>
            )}
          </div>
          <button className="replay" onClick={() => setRunId((x) => x + 1)}>
            ↻ Replay picks
          </button>
        </div>
        <div className="bracket-scroll">
          <div className="bracket">
            <div className="col r1 left">
              <div className="col-label">First round</div>
              {LEFT.r1.map((id) => card(id, "left"))}
            </div>
            <div className="col qf left">
              <div className="col-label">Quarterfinals</div>
              {LEFT.qf.map((id) => card(id, "left"))}
            </div>
            <div className="col sf left">
              <div className="col-label">Semifinal</div>
              {LEFT.sf.map((id) => card(id, "left"))}
            </div>
            <div className="col final">
              <AnimatePresence mode="wait">
                <motion.div
                  key={`${runId}-champ`}
                  className="champion"
                  style={{ ["--team" as string]: vivid(champ.color, champ.alt) }}
                  initial={{ opacity: 0, scale: 0.85, y: 20 }}
                  animate={{ opacity: 1, scale: 1, y: 0 }}
                  transition={{ delay: ROUND_DELAY.F + 0.45, duration: 0.6, ease: [0.2, 0.8, 0.2, 1] }}
                >
                  <div className="champ-glow" />
                  <TrophyIcon />
                  <div className="champ-label">National champion</div>
                  <img className="champ-logo" src={champ.logo} alt={champ.school} width={96} height={96} />
                  <div className="champ-name">{champ.school}</div>
                  <div className="champ-meta">
                    #{champ.seed} seed · {pct(result.odds[champ.id].Champ)} title odds
                  </div>
                </motion.div>
              </AnimatePresence>
              {card("FINAL", "center")}
              <div className="final-score">
                Projected: {data.teams[final.a].abbr} {final.scoreA} – {final.scoreB} {data.teams[final.b].abbr}
              </div>
            </div>
            <div className="col sf right">
              <div className="col-label">Semifinal</div>
              {RIGHT.sf.map((id) => card(id, "right"))}
            </div>
            <div className="col qf right">
              <div className="col-label">Quarterfinals</div>
              {RIGHT.qf.map((id) => card(id, "right"))}
            </div>
            <div className="col r1 right">
              <div className="col-label">First round</div>
              {RIGHT.r1.map((id) => card(id, "right"))}
            </div>
          </div>
        </div>
        <p className="hint">Tap any game for the full breakdown.</p>
      </section>

      <section className="board-wrap" aria-label="Live lens leaderboard">
        <div className="board-head">
          <div>
            <div className="board-title">
              <span className="live-dot" aria-hidden /> Live scoreboard
            </div>
            <p>Every lens&apos;s pick is locked before kickoff and graded when the game goes final. Showing {free ? "unanchored" : "anchored"} picks.</p>
          </div>
          <div className="board-count">
            <b>{nFinal}</b>/11 final
          </div>
        </div>
        <div className="board-grid">
          <div className="board-table">
            <div className="board-row head">
              <span>#</span>
              <span>Lens</span>
              <span>Record</span>
              <span title="Average squared error of the win probability given to the actual winner. Lower is better.">Brier</span>
              <span>Upsets called</span>
            </div>
            {set.standings.map((r, i) => {
              const isMkt = r.id === "market";
              const mm = isMkt ? null : MODES[r.id as ModeId];
              return (
                <motion.button
                  key={`${free}-${r.id}`}
                  className={`board-row ${isMkt ? "bench" : ""} ${r.id === mode ? "on" : ""}`}
                  style={{ ["--accent" as string]: mm?.accent ?? "#94a3b8" }}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.03 * i }}
                  onClick={() => !isMkt && choose(r.id as ModeId)}
                  disabled={isMkt}
                >
                  <span className="rank">{i + 1}</span>
                  <span className="lens">{isMkt ? "Vegas / market favorite" : mm!.name}</span>
                  <span className="rec">
                    {r.w}-{r.l}
                  </span>
                  <span className="num">{r.brier == null ? "—" : r.brier.toFixed(3)}</span>
                  <span className="ups" title={r.called.join("\n")}>
                    {r.upsets || "—"}
                  </span>
                </motion.button>
              );
            })}
          </div>
          <div className="wire">
            <div className="panel-title">Oracle wire</div>
            {recaps.length ? (
              recaps.slice(0, 6).map((r) => (
                <div key={`${r.slotId}-${r.at}`} className="wire-item">
                  <time>{kickoffLabel(r.at)}</time>
                  <p>{r.text}</p>
                </div>
              ))
            ) : (
              <p className="wire-empty">
                No games final yet.
                {nextUp && result.games[nextUp.id] && (
                  <>
                    {" "}
                    Next up: {data.teams[result.games[nextUp.id].a].school} vs. {data.teams[result.games[nextUp.id].b].school}, {kickoffLabel(nextUp.kickoff)}.
                  </>
                )}{" "}
                Recaps land here after every final whistle.
              </p>
            )}
          </div>
        </div>
      </section>

      <section className="edge-wrap" aria-label="Edge board">
        <div className="edge-head">
          <div>
            <div className="edge-title">Edge board</div>
            <p>The biggest gaps between the oracles and the betting markets. Tap a card to see why.</p>
          </div>
          <div className="edge-filter" role="tablist">
            <button className={edgeScope === "all" ? "on" : ""} onClick={() => setEdgeScope("all")}>
              All lenses
            </button>
            <button className={edgeScope === "mode" ? "on" : ""} onClick={() => setEdgeScope("mode")} style={{ ["--accent" as string]: meta.accent }}>
              {meta.name}
            </button>
          </div>
        </div>
        <div className="edge-grid">
          {topEdges.map((e, i) => {
            const t = data.teams[e.team];
            const o = data.teams[e.opp];
            const gap = Math.round((e.lensP - e.mktP) * 100);
            const mm = MODES[e.mode];
            const tc = vivid(t.color, t.alt);
            return (
              <motion.button
                key={`${edgeScope}-${e.mode}-${e.slotId}`}
                className="edge"
                style={{ ["--accent" as string]: mm.accent, ["--team" as string]: tc }}
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.05 * i }}
                onClick={() => {
                  choose(e.mode);
                  setOpenSlot(e.slotId);
                }}
              >
                <div className="edge-top">
                  <span className="edge-mode">{mm.name}</span>
                  <span className="edge-round">{slotById[e.slotId].label}</span>
                </div>
                <div className="edge-match">
                  <img src={t.logo} alt="" width={30} height={30} />
                  <div>
                    <b>{t.school}</b>
                    <span>
                      vs #{o.seed} {o.school}
                    </span>
                  </div>
                  <em>{gap > 0 ? `+${gap}` : gap}</em>
                </div>
                <div className="edge-bars">
                  <div className="eb">
                    <span>Oracle</span>
                    <i>
                      <motion.u initial={{ width: 0 }} animate={{ width: pct(e.lensP) }} transition={{ delay: 0.2 + 0.05 * i, duration: 0.6 }} />
                    </i>
                    <b>{pct(e.lensP)}</b>
                  </div>
                  <div className="eb mkt">
                    <span>{e.source === "Kalshi" ? "Kalshi" : "Market"}</span>
                    <i>
                      <motion.u initial={{ width: 0 }} animate={{ width: pct(e.mktP) }} transition={{ delay: 0.25 + 0.05 * i, duration: 0.6 }} />
                    </i>
                    <b>{pct(e.mktP)}</b>
                  </div>
                </div>
              </motion.button>
            );
          })}
        </div>
        <p className="hint">Kalshi game prices for first-round games; later rounds use win odds implied by Kalshi and Polymarket title prices.</p>
      </section>

      <section className="panels">
        <div className="panel odds">
          <div className="panel-title">Title odds · {meta.name}</div>
          <div className="odds-head">
            <span />
            <span>QF</span>
            <span>Semis</span>
            <span>Final</span>
            <span title="Kalshi + Polymarket title odds">Market</span>
            <span>Title</span>
          </div>
          {ranked.map((t, i) => {
            const o = result.odds[t.id];
            return (
              <motion.div
                key={`${mode}-${t.id}`}
                className="odds-row"
                initial={{ opacity: 0, x: -12 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: 0.03 * i }}
              >
                <div className="odds-team">
                  <span className="seed">{t.seed}</span>
                  <img src={t.logo} alt="" width={22} height={22} />
                  <span>{t.school}</span>
                </div>
                <span className="num">{pct(o.QF)}</span>
                <span className="num">{pct(o.SF)}</span>
                <span className="num">{pct(o.F)}</span>
                <span className={`num mkt ${o.Champ - (data.marketTitle[t.id] ?? 0) > 0.03 ? "up" : (data.marketTitle[t.id] ?? 0) - o.Champ > 0.03 ? "down" : ""}`}>{((data.marketTitle[t.id] ?? 0) * 100).toFixed(1)}%</span>
                <span className="title-bar">
                  <span className="bar" style={{ width: `${(o.Champ / maxChamp) * 100}%`, background: vivid(t.color, t.alt) }} />
                  <span className="num strong">{(o.Champ * 100).toFixed(1)}%</span>
                </span>
              </motion.div>
            );
          })}
        </div>

        <div className="panel side">
          <div className="panel-title">Where the oracles disagree</div>
          <div className="disagree">
            {MODE_IDS.map((m) => {
              const r = set.results[m];
              const c = data.teams[r.champion];
              const upsets = Object.values(r.games).filter((g) => data.teams[g.winner].seed > Math.min(data.teams[g.a].seed, data.teams[g.b].seed)).length;
              return (
                <button key={m} className={`dis-row ${m === mode ? "on" : ""}`} onClick={() => choose(m)} style={{ ["--accent" as string]: MODES[m].accent }}>
                  <span className="dis-mode">{MODES[m].name}</span>
                  <img src={c.logo} alt="" width={28} height={28} />
                  <span className="dis-champ">{c.school}</span>
                  <span className="dis-upsets">
                    {upsets} upset{upsets === 1 ? "" : "s"}
                  </span>
                </button>
              );
            })}
          </div>
          <div className="panel-title spaced">Game-day conditions</div>
          <div className="conditions">
            {data.slots.map((s) => (
              <div key={s.id} className="cond-row">
                <span className="cond-game">{s.round === "R1" ? s.city.split(",")[0] : s.round === "F" ? "Title game" : s.label.replace(" Bowl", "")}</span>
                  <span className="cond-when">{kickoffLabel(s.kickoff)}</span>
                  <span className={`cond-wx ${s.weather?.source ?? ""}`}>{s.weather?.summary ?? "—"}</span>
                </div>
              ))}
          </div>
        </div>
      </section>

      <footer className="foot">
        <div>
          Data: ESPN (stats, schedules, news, DraftKings lines, 487 historical bowl and playoff games) · Kalshi and Polymarket (prices) · Action Network (bet splits) · Open-Meteo (forecasts and climate) ·{" "}
          {data.sentiment?.source === "reddit-live" ? "Reddit API (r/CFB, last 7 days)" : data.sentiment?.source === "reddit-mirror" ? "r/CFB posts and comments, last 7 days (Arctic Shift mirror)" : "r/CFB comment archive"}
          {data.sentiment?.windowEnd ? ` through ${new Date(data.sentiment.windowEnd).toLocaleDateString("en-US", { month: "short", day: "numeric" })}` : ""}.
        </div>
        <div>
          Lines and weather refreshed {timeAgo(data.updatedAt)} · sentiment {timeAgo(data.sentiment?.updatedAt ?? null)} ·{" "}
          <a href={SESSION_URL} target="_blank" rel="noreferrer">
            Request changes
          </a>
        </div>
      </footer>

      <AnimatePresence>
        {openSlot && (
          <GameDrawer
            key={openSlot}
            slot={slotById[openSlot]}
            game={result.games[openSlot]}
            final={finals[openSlot]}
            lock={lockOf(openSlot)}
            teams={data.teams}
            mode={mode}
            quotes={data.quotes}
            sentiment={data.sentiment}
            onClose={() => setOpenSlot(null)}
          />
        )}
      </AnimatePresence>
    </main>
  );
}

function GameCard({
  slot, game, teams, side, accent, final, lock, onOpen,
}: { slot: ViewSlot; game: GamePick; teams: Record<string, ViewTeam>; side: "left" | "right" | "center"; accent: string; final?: Final; lock?: LockedPick; onOpen: () => void }) {
  const delay = ROUND_DELAY[slot.round];
  const called = final && lock ? lock.winner === final.winner : null;
  const rows: [string, number][] = [
    [game.a, game.pA],
    [game.b, 1 - game.pA],
  ];
  return (
    <motion.button
      className={`game ${side} round-${slot.round} ${final ? "final" : ""}`}
      onClick={onOpen}
      initial={{ opacity: 0, y: 14, filter: "blur(6px)" }}
      animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
      transition={{ delay, duration: 0.45, ease: [0.2, 0.8, 0.2, 1] }}
      whileHover={{ y: -2 }}
      style={{ ["--accent" as string]: accent }}
    >
      <div className="game-label">
        <span>{slot.label}</span>
        {final ? (
          <span className={`game-verdict ${called ? "hit" : called === false ? "miss" : ""}`}>{called ? "✓ Called" : called === false ? "✗ Missed" : "Final"}</span>
        ) : (
          <span className="game-venue">{slot.city.split(",")[0]}</span>
        )}
      </div>
      {rows.map(([id, p], i) => {
        const t = teams[id];
        const win = (final?.winner ?? game.winner) === id;
        return (
          <motion.div
            key={id}
            className={`team-row ${win ? "win" : "lose"}`}
            style={{ ["--team" as string]: vivid(t.color, t.alt) }}
            initial={{ opacity: 0, x: side === "right" ? 10 : -10 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: delay + 0.08 * i, duration: 0.35 }}
          >
            <motion.span
              className="win-fill"
              initial={{ scaleX: 0 }}
              animate={{ scaleX: win ? 1 : 0 }}
              transition={{ delay: delay + 0.35, duration: 0.5, ease: "easeOut" }}
            />
            <span className="seed">{t.seed}</span>
            <img src={t.logo} alt="" width={24} height={24} />
            <span className="school">
              <span className="full">{t.school}</span>
              <span className="short">{t.abbr}</span>
            </span>
            <span className={`score ${final ? "actual" : ""}`} title={final ? "Final score" : `${pct(p)} win probability`}>
              {final ? (id === final.a ? final.scoreA : final.scoreB) : i === 0 ? game.scoreA : game.scoreB}
            </span>
            <motion.span className="prob-bar" initial={{ width: 0 }} animate={{ width: pct(p) }} transition={{ delay: delay + 0.3, duration: 0.6 }} />
          </motion.div>
        );
      })}
    </motion.button>
  );
}
