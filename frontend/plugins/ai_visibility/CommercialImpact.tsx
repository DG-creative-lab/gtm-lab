import { useState } from "react";
import "./replication.css";
import "./diagnosis.css";
import "./blend-repair.css";

type Counts = { cards: number; answers: number; picks: number };
type Selection = Record<string, string>;
type Score = Counts & { selected: Selection };
type Arm = "baseline" | "variant";
type Card = {
  slot: string;
  rank: number | null;
  pick: boolean;
  arm: Arm;
  surface: string;
  link: string | null;
  expected: string | null;
  reason: string;
  flags: string[];
  url: string;
};
export type ImpactData = {
  total: number;
  suitable: number;
  scored: Counts;
  shared: Counts;
  direct: Counts;
  evidence: string;
  control_mentions: string[];
  arms: Record<Arm, string>;
  lines: Card[];
  summary: { surface: string; arm: Arm; n: number }[];
  scenarios: {
    mode: string;
    label: string;
    saved: string | null;
    before: Score;
    after: Score;
  }[];
  steps: string[];
  profile: Selection;
  fresh: Selection;
  restricted: boolean;
};

function readings(values: Selection) {
  const names: Record<string, string> = {
    house: "House Decaf",
    dark: "Dark Decaf",
    shared: "Shared page",
  };
  return (
    Object.entries(values)
      .map(([key, v]) => names[key] + " → " + v)
      .join(" · ") || "No usable readings"
  );
}

export default function CommercialImpact({
  data: d,
  citations,
}: {
  data: ImpactData;
  citations?: () => void;
}) {
  const [mode, setMode] = useState("initial");
  const [saved, setSaved] = useState("");
  const { before, after } = d.scenarios.find(
    (s) => s.mode === mode && (s.saved ?? "") === saved,
  )!;
  const measures = {
    cards: "Recommendations",
    answers: "Distinct answers",
    picks: "Explicit picks",
  };
  const correct = (cards: Card[], score: Score) =>
    cards.filter((c) => c.link && score.selected[c.link] === c.expected).length;
  const excluded = d.lines.filter((c) => !c.link);
  return (
    <section aria-label="Commercial impact" className="rp dx br">
      <small>Local simulation · {d.evidence}</small>
      <h2>Which links open the intended blend?</h2>
      <p>
        Keep every recommendation and link fixed. Change the starting conditions
        for all visits and compare the final selection.
      </p>
      <div className="rpOptions">
        <label>
          Original behaviour
          <select value={mode} onChange={(e) => setMode(e.target.value)}>
            {d.scenarios
              .filter((s) => !s.saved)
              .map((s) => (
                <option key={s.mode} value={s.mode}>
                  {s.label}
                </option>
              ))}
          </select>
        </label>
        <label>
          Saved blend
          <select value={saved} onChange={(e) => setSaved(e.target.value)}>
            {d.scenarios
              .filter((s) => s.mode === mode)
              .map((s) => (
                <option key={s.saved ?? ""} value={s.saved ?? ""}>
                  {s.saved ?? "None · fresh profile"}
                </option>
              ))}
          </select>
        </label>
      </div>
      <div aria-live="polite" className="brPreview">
        <b>Correct blend · Before → With repair</b>
        <div className="dxStages">
          {(Object.keys(measures) as (keyof Counts)[]).map((k) => (
            <div key={k}>
              <small>{measures[k]}</small>
              {before[k]} → {after[k]}
              <small>out of {d.scored[k]}</small>
            </div>
          ))}
        </div>
        <small>
          Each answer counts once if any scored link works. A pick counts only
          if its own link works.
        </small>
      </div>
      <p>
        Exact links · {d.direct.cards} in {d.direct.answers} answers. Shared
        links · {d.shared.cards} in {d.shared.answers} answers. A shared page
        can match by coincidence when a shopper has saved the intended blend.
      </p>
      <div className="rpMetric">
        <h2>Where the links appeared</h2>
        <small>
          {d.suitable} suitable answers across both questions. Counts below
          refer to recommendations.
        </small>
        {d.summary.map((s) => {
          const cards = d.lines.filter(
            (c) => c.surface === s.surface && c.arm === s.arm,
          );
          const n = cards.filter((c) => c.link).length;
          return (
            <div className="brScore" key={s.surface + s.arm}>
              <div>
                <b>{s.surface}</b>
                <span>
                  {n
                    ? correct(cards, before) +
                      " → " +
                      correct(cards, after) +
                      " of " +
                      n
                    : "None scored"}
                </span>
              </div>
              <small>
                {d.arms[s.arm]} · {s.n} answers · {cards.length} recommendations
                · {cards.length - n} unscored
              </small>
            </div>
          );
        })}
      </div>
      {[true, false].map((scored) => (
        <details key={String(scored)}>
          <summary>
            {scored
              ? "Trace the scored links (" + d.scored.cards + ")"
              : "Why some recommendations are unscored (" +
                excluded.length +
                ")"}
          </summary>
          {d.lines
            .filter((c) => Boolean(c.link) === scored)
            .map((c, i) => (
              <div key={i} className="brScore">
                <small>
                  {c.slot} · {c.surface} · {d.arms[c.arm]}
                  {c.rank ? " · #" + c.rank : ""}
                  {c.pick ? " · Pick" : ""}
                </small>
                {c.link ? (
                  <div>
                    <b>
                      {c.expected} · {c.link === "shared" ? "Shared" : "Exact"}
                    </b>
                    <span>
                      {before.selected[c.link]} → {after.selected[c.link]}
                    </span>
                  </div>
                ) : (
                  <b>{c.reason}</b>
                )}
                {c.flags.map((f, i) => (
                  <small key={i}>{f}</small>
                ))}
                {c.url && <small>{c.url}</small>}
              </div>
            ))}
        </details>
      ))}
      <details>
        <summary>Controls and browser observations</summary>
        <p>
          {d.total - d.suitable} of {d.total} responses checked machine
          compatibility. We excluded them from this estimate, including any
          conditional Grind picks
          {d.control_mentions.length
            ? " (" + d.control_mentions.join(", ") + ")"
            : ""}
          .
        </p>
        <b>Same profile · history and timing unknown</b>
        <p>{readings(d.profile)}</p>
        <b>Fresh browser checks</b>
        <p>
          {readings(d.fresh)}.{" "}
          {d.restricted && "Access restricted. Public checks remain paused."}
        </p>
        <small>
          These readings describe individual pages. The simulation applies one
          scenario to all scored recommendations. Clicks, orders and sales
          remain unknown.
        </small>
      </details>
      <div className="rpMetric">
        <h2>Campaign priorities</h2>
        {d.steps.map((step, i) => (
          <p key={i}>
            <b>{i + 1}. </b>
            {step}
          </p>
        ))}
      </div>
      {citations && (
        <button className="brLaunch" onClick={citations}>
          Compare Torrié and optimise variant citations
        </button>
      )}
    </section>
  );
}
