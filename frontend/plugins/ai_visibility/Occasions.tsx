import { useState } from "react";
import "./replication.css";
import "./occasions.css";

type Case = {
  slot: string;
  rank: number | null;
  blend: string | null;
  top_three?: boolean | null;
  pick: string;
  cues: string[];
  flagged: boolean;
};
type Totals = {
  shortlist: number;
  wins: number;
  picks: Record<string, number>;
};
export type OccasionData = {
  evidence: string;
  prompts: Record<string, string>;
  orders: string[][];
  platforms: {
    surface: string;
    signal: string;
    test: string;
    counts: Totals[];
    pairs: { round: number; neutral: Case; dinner: Case }[];
    top_three_rounds?: number[];
    language: { product: string; cue: string; hits: number }[];
  }[];
};

function Outcome({ item: r }: { item: Case }) {
  let position = "Grind outside top three";
  if (r.top_three === null) position = "Grind position unresolved";
  else if (r.rank) position = r.blend + " at #" + r.rank;
  else if (r.top_three === true) {
    position =
      r.blend && r.blend !== "Grind unresolved"
        ? r.blend + " · First position unresolved"
        : "Grind in top three · First blend unresolved";
  }
  return (
    <div>
      <strong>{r.pick}</strong>
      <span>{position}</span>
      <small>
        {r.slot}
        {r.flagged && " · Review card"}
      </small>
      {r.cues.length > 0 && <small>{r.cues.join(" · ")}</small>}
    </div>
  );
}
export default function Occasions({ data: d }: { data: OccasionData }) {
  const [index, select] = useState(0);
  const p = d.platforms[index],
    n = p.pairs.length,
    [a, b] = p.counts;
  const topThreeRounds = p.top_three_rounds ?? p.pairs.map((r) => r.round);
  return (
    <section aria-label="Shopper occasions" className="rp occasion">
      <small>{d.evidence} · Exploratory</small>
      <h2>Does the occasion change the choice?</h2>
      <p>
        Both shoppers want home-compostable decaf pods for a Nespresso Original.
        Only one mentions after dinner.
      </p>
      <div role="group" aria-label="Compare platforms" className="ocSwitch">
        {d.platforms.map((s, i) => (
          <button
            key={s.surface}
            aria-pressed={i === index}
            onClick={() => select(i)}
          >
            {s.surface}
          </button>
        ))}
      </div>
      <div aria-live="polite" key={p.surface}>
        <p className="ocFinding">{p.signal}</p>
        <div className="ocGrid ocLabels">
          <span>Grind</span>
          <b>Neutral</b>
          <b>After dinner</b>
        </div>
        {(["shortlist", "wins"] as const).map((k) => {
          const total = k === "shortlist" ? topThreeRounds.length : n;
          return (
            <div key={k} className="ocGrid ocStat">
              <span>{k === "wins" ? "Picked" : "Top three"}</span>
              {[a, b].map((c, i) => (
                <div key={i}>
                  <b>{total ? c[k] + " / " + total : "—"}</b>
                  <div className="ocBar" aria-hidden="true">
                    {Array.from({ length: total }, (_, j) => (
                      <i key={j} className={j < c[k] ? "hit" : ""} />
                    ))}
                  </div>
                </div>
              ))}
            </div>
          );
        })}
        <h3>Who won each round?</h3>
        <small>
          The explicit pick is in bold. Below it are the first Grind product in
          the top three and any attributes mentioned near the choice. “Review
          card” flags a possible discrepancy anywhere in that answer.
        </small>
        <div className="ocGrid ocLabels">
          <span>Round</span>
          <b>Neutral</b>
          <b>After dinner</b>
        </div>
        {p.pairs.map((r) => (
          <div className="ocGrid ocRow" key={r.round}>
            <span>
              {r.round}
              {!topThreeRounds.includes(r.round) && (
                <small>Excluded from top-three comparison</small>
              )}
            </span>
            <Outcome item={r.neutral} />
            <Outcome item={r.dinner} />
          </div>
        ))}
        <details>
          <summary>Which attributes came up?</summary>
          <p>
            Each count covers both questions. A choice can mention several
            attributes. English phrase matching may miss paraphrases. Verify
            product claims before using them.
          </p>
          {p.language.length === 0 && (
            <small>No attributed wording matched.</small>
          )}
          {p.language.map((l) => (
            <div className="ocCue" key={l.product + l.cue}>
              <b>{l.product}</b>
              <span>{l.cue}</span>
              <span>
                {l.hits} /{" "}
                {(a.picks[l.product] || 0) + (b.picks[l.product] || 0)}
              </span>
            </div>
          ))}
        </details>
        <h3>Suggested next check</h3>
        <p>{p.test}</p>
      </div>
      <details>
        <summary>Plan a morning comparison</summary>
        <p>
          Morning has no results yet. Record the first Grind blend, its position
          and the explicit winner separately. Keep settings fixed, use fresh
          conversations and repeat on separate days.
        </p>
        {Object.entries(d.prompts).map(([name, prompt]) => (
          <div key={name}>
            <b>{name}</b>
            <p>{prompt}</p>
          </div>
        ))}
        <b>Six proposed rounds per platform</b>
        <ol>
          {d.orders.map((o) => (
            <li key={o.join()}>{o.join(" → ")}</li>
          ))}
        </ol>
        <small>
          Run both machine controls separately in each round. Pause on
          incompatible recommendations. No searches start here.
        </small>
      </details>
      <small>
        Small paired study. Account history and order may influence answers.
        Choice wording alone cannot explain ranking.
      </small>
    </section>
  );
}
