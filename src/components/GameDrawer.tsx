"use client";

import { motion } from "framer-motion";
import { useEffect } from "react";
import type { GamePick, ModeId } from "@/lib/engines";
import type { ViewData, ViewSlot, ViewTeam } from "@/lib/view";
import type { Final, LockedPick } from "@/lib/ledger";
import { MODES, vivid } from "./theme";

type Props = {
  slot: ViewSlot;
  game: GamePick;
  final?: Final;
  lock?: LockedPick;
  teams: Record<string, ViewTeam>;
  mode: ModeId;
  quotes: ViewData["quotes"];
  sentiment: ViewData["sentiment"];
  onClose: () => void;
};

export default function GameDrawer({ slot, game, final, lock, teams, mode, quotes, sentiment, onClose }: Props) {
  const A = teams[game.a];
  const B = teams[game.b];
  const ca = vivid(A.color, A.alt);
  const cb = vivid(B.color, B.alt);
  const maxPts = Math.max(4, ...game.factors.map((f) => Math.abs(f.pts)));
  const favored = teams[game.pA >= 0.5 ? game.a : game.b];

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <motion.div className="scrim" onClick={onClose} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <motion.aside
        className="drawer"
        role="dialog"
        aria-label={`${A.school} vs ${B.school}`}
        onClick={(e) => e.stopPropagation()}
        initial={{ x: "100%" }}
        animate={{ x: 0 }}
        exit={{ x: "100%" }}
        transition={{ type: "spring", damping: 30, stiffness: 260 }}
        style={{ ["--ca" as string]: ca, ["--cb" as string]: cb, ["--mode" as string]: MODES[mode].accent }}
      >
        <button className="close" onClick={onClose} aria-label="Close">
          ✕
        </button>
        <div className="d-hero">
          <div className="d-label">
            {slot.label} · {slot.venue}
          </div>
          <div className="d-teams">
            {[A, B].map((t, i) => (
              <div key={t.id} className={`d-team ${(final?.winner ?? game.winner) === t.id ? "win" : ""}`}>
                <img src={t.logo} alt="" width={72} height={72} />
                <div className="d-school">{t.school}</div>
                <div className="d-meta">
                  #{t.seed} · {t.record} · {t.conf}
                </div>
                <div className="d-score">{final ? (t.id === final.a ? final.scoreA : final.scoreB) : i === 0 ? game.scoreA : game.scoreB}</div>
              </div>
            ))}
          </div>
          <div className="d-prob">
            <motion.div className="d-prob-a" initial={{ width: "50%" }} animate={{ width: `${game.pA * 100}%` }} transition={{ duration: 0.8, delay: 0.2 }} />
            <span className="l">{Math.round(game.pA * 100)}%</span>
            <span className="r">{Math.round((1 - game.pA) * 100)}%</span>
          </div>
          <p className="d-headline">“{game.headline}”</p>
          {final && (
            <div className={`d-result ${lock ? (lock.winner === final.winner ? "hit" : "miss") : ""}`}>
              <b>Final.</b> {teams[final.winner].school} won.{" "}
              {lock
                ? `${MODES[mode].name} locked ${teams[lock.winner].school} at ${Math.round((lock.winner === final.a ? lock.pA : 1 - lock.pA) * 100)}% before kickoff: ${lock.winner === final.winner ? "called it." : "missed."}`
                : "No pick was locked for this lens before kickoff."}
            </div>
          )}
        </div>

        <div className="d-section">
          <div className="d-section-title">
            <span>{MODES[mode].name} breakdown</span>
            <span className="d-legend">
              <i style={{ background: ca }} /> {A.abbr} <i style={{ background: cb }} /> {B.abbr}
            </span>
          </div>
          {game.factors.map((f, i) => {
            const w = (Math.abs(f.pts) / maxPts) * 50;
            return (
              <motion.div key={f.label} className="factor" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15 + i * 0.05 }}>
                <div className="f-top">
                  <span className="f-label">{f.label}</span>
                  <span className="f-pts" style={{ color: f.pts === 0 ? undefined : f.pts > 0 ? ca : cb }}>
                    {f.pts === 0 ? "even" : `${f.pts > 0 ? A.abbr : B.abbr} +${Math.abs(f.pts).toFixed(1)}`}
                  </span>
                </div>
                <div className="f-bar">
                  <span className="mid" />
                  <motion.span
                    className="fill"
                    style={{ background: f.pts >= 0 ? ca : cb, [f.pts >= 0 ? "right" : "left"]: "50%" }}
                    initial={{ width: 0 }}
                    animate={{ width: `${w}%` }}
                    transition={{ delay: 0.25 + i * 0.05, duration: 0.5 }}
                  />
                </div>
                <div className="f-detail">{f.detail}</div>
              </motion.div>
            );
          })}
          <div className="f-total">
            Net edge: <strong>{favored.school} by {Math.abs(game.edge).toFixed(1)}</strong>
          </div>
        </div>

        {game.twins && (
          <div className="d-section">
            <div className="d-section-title">
              <span>Historical twins</span>
              <span className="d-legend">{game.record ? `${game.record.aWins}-${game.record.n - game.record.aWins} for the ${A.abbr} side` : ""}</span>
            </div>
            {game.twins.map((t, i) => (
              <motion.div key={i} className={`twin ${t.aWon ? "a" : "b"}`} initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.3 + i * 0.08 }}>
                <div className="twin-sim">{t.similarity}%</div>
                <div>
                  <div className="twin-title">{t.title}</div>
                  <div className="twin-result">{t.result}</div>
                  <div className="twin-role">
                    {t.aSide} · <b>{t.aWon ? `${A.abbr} side won` : `${B.abbr} side won`}</b>
                  </div>
                </div>
              </motion.div>
            ))}
          </div>
        )}

        {game.notes && (
          <div className="d-section">
            <div className="d-section-title">
              <span>In the news</span>
              <span className="d-legend">ESPN · last 3 weeks</span>
            </div>
            {game.notes.length === 0 && <p className="none">No coaching, eligibility, injury or portal headlines for either team.</p>}
            {game.notes.map((n, i) => {
              const t = teams[n.team];
              return (
                <a key={i} className="note" href={n.url?.startsWith("https://") ? n.url : undefined} target="_blank" rel="noreferrer" style={{ ["--team" as string]: vivid(t.color, t.alt) }}>
                  <span className="note-cat">
                    {t.abbr} · {n.category}
                  </span>
                  <span className="note-title">{n.title}</span>
                </a>
              );
            })}
          </div>
        )}

        {slot.weather && (
          <div className="d-section">
            <div className="d-section-title">
              <span>Kickoff conditions</span>
              <span className="d-legend">{slot.weather.source === "forecast" ? "Live forecast" : slot.weather.source === "dome" ? "Indoors" : "5-year climate avg"}</span>
            </div>
            <div className="wx-grid">
              <div>
                <b>{slot.weather.tempF != null ? `${Math.round(slot.weather.tempF)}°` : "—"}</b>
                <span>Temp</span>
              </div>
              <div>
                <b>{slot.weather.feelsF != null ? `${Math.round(slot.weather.feelsF)}°` : "—"}</b>
                <span>Feels like</span>
              </div>
              <div>
                <b>{slot.weather.windMph != null ? Math.round(slot.weather.windMph) : "—"}</b>
                <span>Wind mph</span>
              </div>
              <div>
                <b>{slot.weather.precipProb != null ? `${Math.round(slot.weather.precipProb)}%` : "—"}</b>
                <span>Precip</span>
              </div>
            </div>
          </div>
        )}

        {mode === "crowd" && (
          <div className="d-section">
            <div className="d-section-title">
              <span>Overheard on r/CFB</span>
              <span className="d-legend">{sentiment?.source === "reddit-archive" ? "Archive" : "Last 7 days"}</span>
            </div>
            {[A, B].map((t) => {
              const q = quotes[t.id];
              if (!q?.pos && !q?.neg) return null;
              return (
                <div key={t.id} className="quotes" style={{ ["--team" as string]: vivid(t.color, t.alt) }}>
                  <div className="q-team">{t.school}</div>
                  {q.pos && <blockquote className="pos">{q.pos}</blockquote>}
                  {q.neg && <blockquote className="neg">{q.neg}</blockquote>}
                </div>
              );
            })}
          </div>
        )}
      </motion.aside>
    </motion.div>
  );
}
