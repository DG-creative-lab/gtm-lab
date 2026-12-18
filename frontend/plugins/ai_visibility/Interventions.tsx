import { useState } from "react";
import { ArrowUpRight, Check, Download, RotateCcw } from "lucide-react";
import "./interventions.css";

type Counts = Record<
  | "total"
  | "retrieved"
  | "shortlist"
  | "matched"
  | "visible"
  | "exact"
  | "aligned"
  | "unsafe"
  | "new_unsafe"
  | "rescued"
  | "retries",
  number
>;
type Option = {
  id: string;
  changes: string[];
  without: Record<string, Record<string, number>>;
  effort: number;
  counts: Record<string, Counts>;
};
type Data = {
  origin: "simulation";
  version: string;
  changes: Record<
    string,
    {
      name: string;
      effort: number;
      owner: string;
      action: string;
      before: string;
      after: string;
      test: string;
    }
  >;
  views: Record<string, string>;
  options: Option[];
  order: Record<string, string[]>;
  landing: string;
  feed: string;
  limits: string;
  fallback_available: boolean;
  source: string;
  panel: string;
  storefront: string;
  policies: string[];
  queries: {
    query: string;
    position: number | null;
    at: string;
    plan: string;
  }[];
};
export type Impact = Data | { origin: "simulation"; error: string };

const steps: [keyof Counts, string][] = [
  ["retrieved", "Catalogue candidate"],
  ["shortlist", "Top-three card"],
  ["matched", "Unique product match"],
  ["exact", "Exact Decaf link"],
  ["visible", "Decaf displayed"],
  ["aligned", "All signals agree"],
  ["unsafe", "Blend or buy mismatch"],
];

function save(data: Data, option: Option, view: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob(
      [JSON.stringify({ ...data, selected: option.id, view }, null, 2)],
      { type: "application/json" },
    ),
  );
  a.download = "grind-intervention-simulation.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

export function Interventions({
  decide,
  data,
  ask,
}: {
  data: Impact;
  decide?: (option: string) => void;
  ask: () => void;
}) {
  const [view, setView] = useState("all");
  const [selection, select] = useState<string>();
  if ("error" in data)
    return (
      <section className="competition">
        <h1>Intervention impact</h1>
        <p role="status">{data.error}</p>
      </section>
    );
  const { options, changes, order } = data;
  const baseline = options[0];
  const chosen =
    options.find((o) => o.id === (selection ?? order.all[0])) ?? baseline;
  const current = chosen.counts[view],
    before = baseline.counts[view];
  const ranked = order[view].map((id) => options.find((o) => o.id === id)!);
  const describe = (o: Option) =>
    o.changes.map((k) => changes[k].name).join(" + ") || "Shared link baseline";
  const delta = (n: number) => (n > 0 ? "+" + n : n || "0");
  function toggle(key: string) {
    const next = Object.keys(changes).filter((k) =>
      k === key ? !chosen.changes.includes(k) : chosen.changes.includes(k),
    );
    select(next.join("+") || "baseline");
  }
  return (
    <section className="competition impact">
      <div className="ciHead">
        <div>
          <small>GRIND / UK · SIMULATION ONLY</small>
          <h1>Intervention impact</h1>
        </div>
        <button
          onClick={() => save(data, chosen, view)}
          aria-label="Export intervention comparison"
        >
          <Download />
        </button>
      </div>
      <p>
        Which changes help a House Decaf recommendation lead to the right
        ten-pack? Compare {options.length - 1} proposals with the shared link.
      </p>
      {!data.fallback_available && (
        <p role="status">
          Category retry comparisons are withheld until both fallback searches
          are verified.
        </p>
      )}
      <div className="impactTools">
        <label>
          Assumptions
          <select value={view} onChange={(e) => setView(e.target.value)}>
            {Object.entries(data.views).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <button
          onClick={() => {
            setView("all");
            select(undefined);
          }}
        >
          <RotateCcw />
          Reset
        </button>
      </div>
      <div className="impactChoice" role="group" aria-label="Proposed changes">
        {Object.entries(changes).map(([id, c]) => (
          <button
            key={id}
            aria-pressed={chosen.changes.includes(id)}
            onClick={() => toggle(id)}
          >
            <span>{chosen.changes.includes(id) ? <Check /> : null}</span>
            <div>
              {c.name}
              <small>
                {c.effort} effort {c.effort === 1 ? "point" : "points"}
              </small>
            </div>
          </button>
        ))}
      </div>
      <div className="impactResult" aria-live="polite">
        <small>
          {chosen === baseline
            ? "BASELINE"
            : current.new_unsafe
              ? "HOLD FOR REVIEW"
              : ranked[0] === chosen
                ? "FIRST STAGING CANDIDATE"
                : current.aligned > before.aligned
                  ? "STAGING CANDIDATE"
                  : "NO ALIGNMENT GAIN"}{" "}
          · {chosen.effort} EFFORT POINTS
        </small>
        <div className="impactMetrics">
          <div>
            <b>
              {current.aligned}
              <span> / {current.total}</span>
            </b>
            <small>Aligned cases</small>
          </div>
          <div>
            <b>{current.rescued}</b>
            <small>Mismatches resolved</small>
          </div>
          <div>
            <b>{current.new_unsafe}</b>
            <small>New mismatches</small>
          </div>
        </div>
        <p>
          {current.new_unsafe
            ? "This proposal introduces new mismatches. A higher total cannot offset a newly incorrect destination."
            : !current.shortlist
              ? "No simulated card reached the top three under these assumptions."
              : current.unsafe
                ? current.unsafe +
                  " of " +
                  current.shortlist +
                  " top-three cards still show another blend or point to another HTML buy target."
                : "Every top-three card shows Decaf and has a matching HTML buy target."}
        </p>
        {view === "strict" && (
          <p>Unknown subscription terms exclude an offer in this comparison.</p>
        )}
        {view === "stripped" && (
          <p>
            The assistant drops the variant selector. The storefront receives
            the shared link.
          </p>
        )}
      </div>
      {decide &&
        order.all.includes(chosen.id) &&
        chosen.changes.includes("url") &&
        !chosen.changes.includes("fallback") && (
          <button onClick={() => decide(chosen.id)}>
            Review staging brief <ArrowUpRight />
          </button>
        )}
      <h3>Where does the change help?</h3>
      <div className="ciTable">
        <table>
          <thead>
            <tr>
              <th>Check</th>
              <th>Baseline</th>
              <th>Proposed</th>
              <th>Change</th>
            </tr>
          </thead>
          <tbody>
            {steps.map(([k, label]) => {
              const diff = current[k] - before[k];
              return (
                <tr key={k}>
                  <th scope="row">{label}</th>
                  <td>{before[k]}</td>
                  <td>{current[k]}</td>
                  <td className={diff ? "moved" : ""}>{delta(diff)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="sub">
        All {current.total} synthetic cases stay in the comparison. The card
        checks overlap. Alignment requires a top-three card, a unique Decaf
        match, Decaf on screen, the right HTML buy target and a verified
        structured offer.{" "}
        {current.retries > 0 &&
          "A category lookup was added in " + current.retries + " cases."}
      </p>
      <h3>Test order under these assumptions</h3>
      {ranked.length === 0 ? (
        <p>
          No proposal adds aligned cases without introducing new mismatches.
        </p>
      ) : (
        ranked.map((o, i) => (
          <button
            key={o.id}
            className="impactRank"
            aria-pressed={o === chosen}
            onClick={() => select(o.id)}
          >
            <span>{i + 1}</span>
            <div>
              {describe(o)}
              <small>
                {o.counts[view].aligned} aligned · {o.effort} effort points
              </small>
            </div>
          </button>
        ))
      )}
      <p className="sub">
        Only gains with zero new mismatches qualify. More aligned cases come
        first, then lower relative effort and more unique matches. Effort points
        are planning assumptions.
      </p>
      {chosen.changes.length > 0 && (
        <>
          <h3>How to test the selected changes</h3>
          {chosen.changes.map((k) => (
            <div key={k} className="impactTest">
              <small>{changes[k].owner}</small>
              <strong>{changes[k].name}</strong>
              <p>{changes[k].action}</p>
              <dl>
                <div>
                  <dt>Control</dt>
                  <dd>{changes[k].before}</dd>
                </div>
                <div>
                  <dt>Proposed</dt>
                  <dd>{changes[k].after}</dd>
                </div>
              </dl>
              <p>
                Remove only this change and {chosen.without[k][view]} of{" "}
                {current.total} cases align, compared with {current.aligned} in
                the selected proposal.
              </p>
              <p className="sub">{changes[k].test}</p>
            </div>
          ))}
        </>
      )}
      <h3>Before any live change</h3>
      <p>
        {data.landing} {data.feed}
      </p>
      <details>
        <summary>Model assumptions and source checks</summary>
        <p>
          The baseline uses the shared taster-pack URL. Two prompts × three
          search depths (3, 5, 10) × six ranking rules × two naming states × two
          selector outcomes × three storefront rules × three saved preferences
          give 1,296 equally weighted cases. The one-off proof requirement is a
          separate replay.
        </p>
        <p>Ranking rules · {data.policies.join(" · ")}.</p>
        <p>
          Cards start generic or named. A naming change assumes the assistant
          copies the blend. A supplied selector may survive or be dropped. The
          storefront can force House, favour the saved blend or favour the URL.
          Shared pages keep their original behaviour. Each rule is tested with
          no preference, House and House Decaf saved.
        </p>
        <p>
          UK catalogue · {data.source}. Verified full and category queries are
          listed below.
        </p>
        {data.queries.map((q) => (
          <div key={q.query} className="impactTest">
            <small>
              {q.at.slice(0, 10)} ·{" "}
              {q.position === null
                ? "Not on observed page"
                : "Position " + q.position}{" "}
              · Subscription {q.plan.toLowerCase()}
            </small>
            {q.query}
          </div>
        ))}
        <p>
          Ranking panel · {data.panel} · Storefront reference ·{" "}
          {data.storefront}
        </p>
      </details>
      <p className="sub">{data.limits}</p>
      <button className="primary" onClick={ask}>
        Ask about the full comparison <ArrowUpRight />
      </button>
    </section>
  );
}
