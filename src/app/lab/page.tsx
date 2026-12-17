import type { Metadata } from "next";
import Link from "next/link";
import research from "@/data/research.json";
import { MODES } from "@/components/theme";
import type { ModeId } from "@/lib/modes";

export const metadata: Metadata = {
  title: "Research Lab · The Oracle",
  description: "15 candidate CFP prediction lenses, each researched and backtested by its own Devin against the Vegas closing line.",
};

type Lens = {
  slug: string; name: string; mode: ModeId | null; branch: string; verdict: "edge" | "weak" | "none" | "insufficient-data";
  ats: number; atsN: number; top: number; permP: number; coverage: number; su: number; llGain: number; flips: number; flipWin: number;
  feature: string; finding: string; take: string; caveats: string; sources: string | null;
};
const R = research as unknown as { asOf: string; games: number; atsN: number; breakeven: number; suVegas: number; lenses: Lens[] };
const REPO = "https://github.com/ramiz-bozai/cfp-oracle";
const LO = 0.44, HI = 0.61;
const x = (v: number) => `${((Math.min(HI, Math.max(LO, v)) - LO) / (HI - LO)) * 100}%`;
const pct = (v: number) => `${(v * 100).toFixed(1)}%`;
const VERDICT: Record<Lens["verdict"], string> = { edge: "Edge", weak: "Weak signal", none: "No edge", "insufficient-data": "Too little data" };

export default function Lab() {
  const lenses = R.lenses;
  const count = (v: Lens["verdict"]) => lenses.filter((l) => l.verdict === v).length;
  return (
    <main className="shell lab">
      <div className="backdrop" aria-hidden />
      <nav className="lab-nav">
        <Link href="/">← Back to the bracket</Link>
      </nav>
      <header className="hero">
        <div className="eyebrow">The Oracle · Research Lab</div>
        <h1 className="title">
          15 lenses. <span>15 Devins.</span>
        </h1>
        <p className="subtitle">
          Each candidate lens went to its own Devin, which collected the data, built the feature and backtested it against the Vegas closing line on {R.games} played bowl and playoff games (2014–2025).
        </p>
      </header>

      <section className="lab-stats">
        <div><b>{lenses.length}</b><span>lenses tested</span></div>
        <div><b>{R.atsN}</b><span>games graded ATS</span></div>
        <div className="edge"><b>{count("edge")}</b><span>edges</span></div>
        <div className="weak"><b>{count("weak")}</b><span>weak signal</span></div>
        <div className="none"><b>{count("none")}</b><span>no edge</span></div>
      </section>

      <section className="lab-caution">
        <b>Read with care.</b> With 15 tests at p &lt; 0.05, about one would pass by luck alone. Both edges are borderline (p = 0.047 and 0.044) and come almost entirely from the 2020–2025 transfer-portal era. The closing line is very hard to beat, and 12 of 15 ideas didn&apos;t.
      </section>

      <section className="lab-board" aria-label="Ranking">
        <div className="lab-board-head">
          <div className="board-title">Against the spread</div>
          <div className="lab-legend">
            <span><i className="lg-bar" /> All games</span>
            <span><i className="lg-dot" /> Strongest third of signals</span>
            <span><i className="lg-line" /> 52.4% break-even</span>
          </div>
        </div>
        <div className="lab-axis">
          {[0.45, 0.5, 0.55, 0.6].map((t) => (
            <span key={t} style={{ left: x(t) }}>{Math.round(t * 100)}%</span>
          ))}
        </div>
        {lenses.map((l, i) => {
          const accent = l.mode ? MODES[l.mode].accent : l.verdict === "none" ? "#5b6377" : "#f5c66a";
          return (
            <a key={l.slug} href={`#${l.slug}`} className={`lab-row v-${l.verdict}`} style={{ ["--accent" as string]: accent }}>
              <span className="rank">{i + 1}</span>
              <span className="lab-name">
                {l.name}
                {l.mode && <em>In the app</em>}
              </span>
              <span className="lab-track">
                <i className="be" style={{ left: x(R.breakeven) }} />
                <u style={{ left: x(Math.min(l.ats, 0.5)), width: `calc(${x(Math.max(l.ats, 0.5))} - ${x(Math.min(l.ats, 0.5))})` }} className={l.ats >= 0.5 ? "pos" : "neg"} />
                <b style={{ left: x(l.top) }} title={`Strongest third: ${pct(l.top)}`} />
              </span>
              <span className="num">{pct(l.ats)}</span>
              <span className={`chip ${l.verdict}`}>{VERDICT[l.verdict]}</span>
            </a>
          );
        })}
      </section>

      <section className="lab-cards">
        {lenses.map((l) => {
          const accent = l.mode ? MODES[l.mode].accent : l.verdict === "none" ? "#8a93a8" : "#f5c66a";
          return (
            <article key={l.slug} id={l.slug} className={`lab-card v-${l.verdict}`} style={{ ["--accent" as string]: accent }}>
              <div className="lab-card-top">
                <h2>{l.name}</h2>
                <span className={`chip ${l.verdict}`}>{VERDICT[l.verdict]}</span>
              </div>
              <div className="lab-metrics">
                <div><span>ATS</span><b>{pct(l.ats)}</b></div>
                <div><span>Top third</span><b>{pct(l.top)}</b></div>
                <div><span>Perm. p</span><b>{l.permP.toFixed(3)}</b></div>
                <div><span>Overrules Vegas</span><b>{Math.round(l.flipWin * l.flips)}-{l.flips - Math.round(l.flipWin * l.flips)}</b></div>
                <div><span>Coverage</span><b>{Math.round(l.coverage * 100)}%</b></div>
              </div>
              <p className="lab-finding">{l.finding}</p>
              <div className="lab-take">
                <span>This year</span>
                <p>{l.take}</p>
              </div>
              <details>
                <summary>Method and caveats</summary>
                <p><b>Feature.</b> {l.feature}</p>
                {l.sources && <p><b>Data.</b> {l.sources}</p>}
                <p><b>Caveats.</b> {l.caveats}</p>
              </details>
              <div className="lab-foot">
                {l.mode ? (
                  <Link href={`/?mode=${l.mode}`}>Open {MODES[l.mode].name} in the bracket →</Link>
                ) : (
                  <span>Not added to the app</span>
                )}
                <a href={`${REPO}/tree/${l.branch}/research/${l.slug}`} target="_blank" rel="noreferrer">
                  Code and data
                </a>
              </div>
            </article>
          );
        })}
      </section>

      <section className="lab-method">
        <div className="board-title">How every lens was graded</div>
        <ul>
          <li>Same harness for all 15: each season is predicted by a model fit only on the other 11 seasons.</li>
          <li>ATS: does the lens pick the side that covers the closing spread? 52.4% is the break-even at standard −110 odds.</li>
          <li>Permutation p: how often a shuffled, meaningless feature correlates with spread results as strongly.</li>
          <li>Overrules Vegas: games where adding the lens to the line changes the predicted winner, and how those went.</li>
          <li>No lookahead: every feature uses only information available before kickoff.</li>
          <li>Six canceled bowls (0–0 placeholders) are excluded, and pushes are not graded ATS. The write-ups for lenses not in the app come from each Devin&apos;s first run, which included them, so their figures can differ from the tiles by a few tenths.</li>
        </ul>
      </section>

      <footer className="foot">
        <div>Research run {R.asOf}. Each lens has its own branch with raw data, scripts, results and a README.</div>
        <div><Link href="/">Back to the bracket</Link></div>
      </footer>
    </main>
  );
}
