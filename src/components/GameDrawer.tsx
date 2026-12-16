"use client";

import { motion } from "framer-motion";
import { useEffect } from "react";
import type { GamePick, ModeId } from "@/lib/engines";
import type { ViewData, ViewSlot, ViewTeam } from "@/lib/view";
import { MODES, vivid } from "./theme";

type Props = {
  slot: ViewSlot;
  game: GamePick;
  teams: Record<string, ViewTeam>;
  mode: ModeId;
  quotes: ViewData["quotes"];
  sentiment: ViewData["sentiment"];
  onClose: () => void;
};

export default function GameDrawer({ slot, game, teams, mode, quotes, sentiment, onClose }: Props) {
  const A = teams[game.a];
  const B = teams[game.b];
  const ca = vivid(A.color, A.alt);
  const cb = vivid(B.color, B.alt);
  const maxPts = Math.max(4, ...game.factors.map((f) => Math.abs(f.pts)));
  const winner = teams[game.winner];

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
              <div key={t.id} className={`d-team ${game.winner === t.id ? "win" : ""}`}>
                <img src={t.logo} alt="" width={72} height={72} />
                <div className="d-school">{t.school}</div>
                <div className="d-meta">
                  #{t.seed} · {t.record} · {t.conf}
                </div>
                <div className="d-score">{i === 0 ? game.scoreA : game.scoreB}</div>
              </div>
            ))}
          </div>
          <div className="d-prob">
            <motion.div className="d-prob-a" initial={{ width: "50%" }} animate={{ width: `${game.pA * 100}%` }} transition={{ duration: 0.8, delay: 0.2 }} />
            <span className="l">{Math.round(game.pA * 100)}%</span>
            <span className="r">{Math.round((1 - game.pA) * 100)}%</span>
          </div>
          <p className="d-headline">“{game.headline}”</p>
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
            Net edge: <strong>{winner.school} by {Math.abs(game.edge).toFixed(1)}</strong>
          </div>
        </div>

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
