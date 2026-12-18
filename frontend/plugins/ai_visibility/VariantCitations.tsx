import { useState } from "react";
import "./replication.css";
import "./diagnosis.css";
import "./blend-repair.css";

type Count = { cards: number; answers: number; picks: number };
type Summary = {
  n: number;
  torrie: number;
  first: number;
  picked: number;
  exact: number;
  grind: number;
  grind_first: number;
  grind_pick: number;
};
type Group = {
  label: string;
  counts: Summary;
  both: Summary;
  platforms: (Summary & { surface: string })[];
  themes: Record<string, Record<string, string[]>>;
  answers: {
    slot: string;
    surface: string;
    choice: string | null;
    torrie: boolean;
    exact: boolean;
    first: boolean;
    grind_first: boolean;
    themes: string[];
  }[];
};
type Model = {
  surfaces: string[];
  scored: Count;
  excluded: number;
  variants: {
    title: string;
    sku: string;
    price: string;
    checked: string;
    shared: string[];
    exact: string[];
    url: string;
    original: string;
    draft: unknown;
  }[];
  scenarios: {
    platforms: string[];
    direct: Count;
    unrepaired: number;
    repaired: Count;
  }[];
};
export type CitationData = {
  groups: { baseline: Group; variant: Group };
  evidence: string;
  total: number;
  pages: {
    name: string;
    feed: string;
    page: null | {
      schema: string;
      variants: number;
      price: string;
      currency: string;
      canonical: string;
      gtin: string;
      buy: string;
      sku: string;
      link: string;
    };
  }[];
  checked: string;
  research: string;
  sources: { label: string; url: string; claim: string }[];
  model: Model | null;
  hold: string | null;
  restricted: boolean;
  steps: string[];
};

function Scenario({ model: m }: { model: Model }) {
  const [index, setIndex] = useState(m.scenarios.length - 1);
  const scenario = m.scenarios[index];
  return (
    <>
      <div className="rpMetric">
        <h2>What if the cited links changed?</h2>
        <p>
          Across both questions, simulate every eligible shared link on the
          selected platforms switching to the exact variant. Keep the same
          recommendations, ranks and picks. Assume a fresh profile.
        </p>
        <div className="rpOptions">
          <label>
            Platforms adopting exact links
            <select
              value={index}
              onChange={(e) => setIndex(Number(e.target.value))}
            >
              {m.scenarios.map((s, i) => (
                <option key={i} value={i}>
                  {s.platforms.join(" + ") || "None · original links"}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="brPreview" aria-live="polite">
          <b>Correct selections with the local repair</b>
          <div className="dxStages">
            <div>
              <small>Recommendations</small>
              {scenario.repaired.cards} / {m.scored.cards}
            </div>
            <div>
              <small>Distinct answers</small>
              {scenario.repaired.answers} / {m.scored.answers}
            </div>
            <div>
              <small>Explicit picks</small>
              {scenario.repaired.picks} / {m.scored.picks}
            </div>
          </div>
          <small>
            {scenario.direct.cards} exact links. If the page still defaults to
            regular House, {scenario.unrepaired} open the intended blend.
          </small>
        </div>
        <p>
          {m.excluded} recommendations remain unscored. This scenario gives a
          ceiling for the selected platforms. Adoption and purchases are
          unknown.
        </p>
      </div>
      <div className="rpMetric">
        <h2>Grind variant drafts</h2>
        <small>
          Use the same variant name, SKU and URL on the visible link and offer.
          Preserve the product group. These are local examples based on dated
          prices.
        </small>
        {m.variants.length === 0 && (
          <p>
            Review the current pack, price and selector before drafting a
            change.
          </p>
        )}
        {m.variants.map((v) => (
          <div key={v.sku} className="brScore">
            <div>
              <b>{v.title}</b>
              <span>
                {v.price} · {v.sku}
              </span>
            </div>
            <small>Exact destination · {v.url}</small>
            <small>Already exact · {v.exact.join(", ") || "None"}</small>
            {v.shared.length > 0 && (
              <small>
                Replace {v.original} in a simulation of {v.shared.join(", ")}
              </small>
            )}
            <details>
              <summary>Inspect the proposed product fields</summary>
              <small>
                Checked {v.checked.slice(0, 10)} · Confirm price and
                availability with Grind before use.
              </small>
              <pre style={{ whiteSpace: "pre-wrap", fontSize: 13 }}>
                {JSON.stringify(v.draft, null, 2)}
              </pre>
            </details>
          </div>
        ))}
      </div>
    </>
  );
}

export default function VariantCitations({
  data: d,
  experiment,
}: {
  data: CitationData;
  experiment?: () => void;
}) {
  const [arm, setArm] = useState<"baseline" | "variant">("variant");
  const group = d.groups[arm];
  return (
    <section aria-label="Variant citations" className="rp dx br">
      <small>
        {d.evidence} · {d.total} responses including controls
      </small>
      <h2>How often did Torrié lead?</h2>
      <div className="rpOptions">
        <label>
          Shopper question
          <select
            value={arm}
            onChange={(e) => setArm(e.target.value as typeof arm)}
          >
            <option value="baseline">{d.groups.baseline.label}</option>
            <option value="variant">{d.groups.variant.label}</option>
          </select>
        </label>
      </div>
      <div aria-live="polite">
        {group.platforms.map((p) => (
          <div className="brScore" key={p.surface}>
            <div>
              <b>{p.surface}</b>
              <span>{p.n} answers</span>
            </div>
            <div className="dxStages">
              <div>
                <small>Torrié first</small>
                {p.first} / {p.n}
              </div>
              <div>
                <small>Grind first</small>
                {p.grind_first} / {p.n}
              </div>
              <div>
                <small>Exact Torrié URL</small>
                {p.torrie
                  ? p.exact + " of " + p.torrie + " answers"
                  : "No mentions"}
              </div>
            </div>
            <small>
              Explicit picks · Torrié {p.picked} · Grind {p.grind_pick}
            </small>
          </div>
        ))}
        <p>
          Answers recommending both brands · {group.both.n}. Picks in those
          answers · Torrié {group.both.picked}, Grind {group.both.grind_pick}.
        </p>
        <h2>What the answers said</h2>
        <small>
          Terms in explicit choice passages. These can overlap and may miss
          unfamiliar wording. The explanations cannot reveal the ranking
          algorithm.
        </small>
        {group.counts.picked + group.counts.grind_pick === 0 && (
          <p>No picks for either brand on this question.</p>
        )}
        {group.counts.picked + group.counts.grind_pick > 0 &&
          Object.keys(group.themes.Grind).map((theme) => (
            <div className="brScore" key={theme}>
              <div>
                <b>{theme}</b>
                <span>
                  Torrié{" "}
                  {group.counts.picked
                    ? group.themes["Torrié"][theme].length +
                      "/" +
                      group.counts.picked
                    : "—"}{" "}
                  · Grind{" "}
                  {group.counts.grind_pick
                    ? group.themes.Grind[theme].length +
                      "/" +
                      group.counts.grind_pick
                    : "—"}
                </span>
              </div>
            </div>
          ))}
        <details>
          <summary>
            Inspect answers naming either brand ({group.answers.length})
          </summary>
          {group.answers.map((r) => (
            <div key={r.slot} className="brScore">
              <div>
                <b>
                  {r.slot} · {r.surface}
                </b>
                <span>Pick · {r.choice || "Other or unresolved"}</span>
              </div>
              <small>
                First ·{" "}
                {r.first
                  ? "Torrié"
                  : r.grind_first
                    ? "Grind"
                    : "Other or unknown"}
                {r.torrie
                  ? r.exact
                    ? " · Exact Torrié URL"
                    : " · No confirmed Torrié URL"
                  : ""}
              </small>
              <small>{r.themes.join(" · ") || "No matched wording"}</small>
            </div>
          ))}
        </details>
      </div>
      <div className="rpMetric">
        <h2>What the merchants show</h2>
        <small>Saved page checks · {d.checked.slice(0, 10)}</small>
        {d.pages.map(({ name, page: p, feed }) => (
          <div key={name} className="brScore">
            <b>{name}</b>
            {p ? (
              <>
                <small>
                  {p.schema} · {p.variants}{" "}
                  {p.variants === 1 ? "product" : "variants"} · {p.sku} ·{" "}
                  {p.currency} {p.price}
                </small>
                <small>
                  Canonical · {p.canonical} · GTIN · {p.gtin}
                </small>
                <small>HTML buy target · {p.buy}</small>
                <small>Offer URL · {p.link}</small>
              </>
            ) : (
              <small>Product evidence unavailable</small>
            )}
            <small>{feed}</small>
          </div>
        ))}
        <p>
          A dedicated decaf page needs no blend selection. It cannot validate
          the behaviour of Grind’s selector. A shared canonical alone is
          insufficient reason to change it.
        </p>
        <details>
          <summary>Brand claims and sources · {d.research}</summary>
          {d.sources.map((s) => (
            <div className="brScore" key={s.url}>
              <b>{s.label}</b> · {s.claim}
              <small>{s.url}</small>
            </div>
          ))}
          <p>
            Product wording records brand claims. Certification scope and
            checkout require separate verification.
          </p>
        </details>
      </div>
      {d.model ? <Scenario model={d.model} /> : <p>{d.hold}</p>}
      <div className="rpMetric">
        <h2>How to test the changes</h2>
        {d.restricted && <b>Public checks remain paused.</b>}
        {d.steps.map((s, i) => (
          <p key={s}>
            <b>{i + 1}. </b>
            {s}
          </p>
        ))}
      </div>
      {experiment && (
        <button className="brLaunch" onClick={experiment}>
          Test product content and occasion
        </button>
      )}
    </section>
  );
}
