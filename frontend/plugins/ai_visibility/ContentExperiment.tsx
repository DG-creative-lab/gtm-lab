import { useState } from "react";
import { post } from "../../workspace";
import "./replication.css";
import "./diagnosis.css";
import "./blend-repair.css";

type Observation = { n: number; slots: string[] };
type Measure = {
  baseline: { hits: number; n: number };
  variant: { hits: number };
  delta: number;
  change_interval: number[];
  gains: number;
  losses: number;
  ties: number;
};
type Card = {
  title: string;
  price: string;
  summary: string;
  detail?: string;
  url: string;
};
type ReviewResult = {
  label: string;
  before: number;
  after: number;
  pairs: Record<string, { summary: string; detail: string }>;
}[];
export type SavedReview = { basis: string; result: ReviewResult; at: string };
type Plan = {
  basis: string;
  total: number;
  evidence: string;
  prior: boolean;
  paused: boolean;
  observed: ({ label: string } & Record<"Torrié" | "Grind", Observation>)[];
  local: null | {
    trials: (Card & { first: string })[];
    rival: Card;
    result: ReviewResult | null;
  };
  occasion: {
    rounds: number;
    questions: string[];
    surfaces: string[];
    planned: number;
    session: string;
    controls: string[];
  };
  sources: { label: string; claim: string; url: string }[];
};
export type ExperimentData =
  | Plan
  | {
      platforms: ({ surface: string } & Record<"Torrié" | "Grind", Measure>)[];
      limits: string;
    };
export type Actions = {
  project: string;
  created: (id: string) => Promise<void>;
  refresh: () => Promise<void>;
  saved?: SavedReview | null;
  ask: () => void;
};

function Choices({ result }: { result: ReviewResult }) {
  return (
    <div aria-live="polite">
      <h2>Local reviewer choices</h2>
      <small>
        One reviewer · Grind picks when wording moves from detail to summary.
        Repeated exposures can influence the choice.
      </small>
      {result.map((r) => (
        <div key={r.label} className="brScore">
          <div>
            <b>{r.label}</b>
            <span>
              {r.before} → {r.after} of {Object.keys(r.pairs).length}
            </span>
          </div>
          {Object.entries(r.pairs).map(([sku, pair]) => (
            <small key={sku}>
              {sku} · {pair.detail} → {pair.summary}
            </small>
          ))}
        </div>
      ))}
    </div>
  );
}

function Review({ plan: d, actions }: { plan: Plan; actions?: Actions }) {
  const [started, start] = useState(false),
    [choices, set] = useState<string[]>([]),
    [saving, save] = useState(false),
    [error, fail] = useState("");
  const local = d.local;
  if (!local)
    return (
      <p>
        Confirm the ten-pack identities, availability and prices to enable the
        card review.
      </p>
    );
  const result =
    local.result ??
    (actions?.saved?.basis === d.basis ? actions.saved.result : null);
  if (result) return <Choices result={result} />;
  if (d.prior || actions?.saved)
    return (
      <p>
        A review is already recorded against a different version. Keep its
        results separate.
      </p>
    );
  const i = choices.length,
    t = local.trials[i];
  if (!started)
    return (
      <>
        <p>
          Compare Grind with Torrié {local.trials.length} times. We move the
          certification note or one-off terms between the summary and the
          details. Prices and competing offers stay fixed within each pair.
        </p>
        <small>
          Hypothetical cards · One reviewer. This checks your preferences only.
          The exact pack’s certification and purchase terms need verification.
        </small>
        <button
          className="brLaunch"
          disabled={!actions}
          onClick={() => start(true)}
        >
          Start local review
        </button>
      </>
    );
  if (!t)
    return (
      <div className="brPreview">
        <b>All {i} choices are ready</b>
        <p>
          Save once in this project. These decisions stay separate from the
          consumer answers. Leaving before saving discards the review.
        </p>
        <button
          className="brLaunch"
          disabled={!actions || saving}
          onClick={async () => {
            if (!actions || saving) return;
            save(true);
            fail("");
            try {
              const res = await post(
                "/api/projects/" + actions.project + "/content-review",
                { approved: true, basis: d.basis, choices },
              );
              if (!res.ok)
                throw Error(
                  "The review is already saved or the evidence changed. Reopen the experiment.",
                );
              await actions.refresh();
            } catch (e) {
              fail(e instanceof Error ? e.message : "Review unavailable.");
            } finally {
              save(false);
            }
          }}
        >
          {saving ? "Saving…" : "Save local choices"}
        </button>
        {error && <p role="alert">{error}</p>}
      </div>
    );
  const order = t.first === "Grind" ? ["Grind", "Torrié"] : ["Torrié", "Grind"];
  return (
    <div key={i} aria-live="polite">
      <small>
        Local comparison {i + 1} of {local.trials.length} · Hypothetical wording
      </small>
      <p>{d.occasion.questions[1]}</p>
      <b>Which of these two offers would you recommend?</b>
      <div className="rpOptions">
        {order.map((name) => {
          const c: Card = name === "Grind" ? t : local.rival;
          return (
            <div className="brPreview" key={name}>
              <b>{c.title}</b>
              <strong>{c.price}</strong>
              <small>Before delivery</small>
              <p>{c.summary}</p>
              <details>
                <summary>Offer details</summary>
                <small>Nespresso Original · {c.detail}</small>
                <small>{c.url}</small>
              </details>
              <button
                className="brLaunch"
                disabled={!actions}
                onClick={() => set([...choices, name])}
              >
                Choose {name}
              </button>
            </div>
          );
        })}
      </div>
      <button
        className="brLaunch"
        disabled={!actions}
        onClick={() => set([...choices, "Neither"])}
      >
        Neither · insufficient evidence
      </button>
    </div>
  );
}

function Occasion({ plan: d, actions }: { plan: Plan; actions?: Actions }) {
  const o = d.occasion;
  const [saving, save] = useState(false),
    [error, fail] = useState("");
  return (
    <div className="rpMetric">
      <h2>Does the occasion change the pick?</h2>
      <p>
        Compare two fresh answers per round. Both shoppers prefer home
        composting. Only the second question mentions after dinner.
      </p>
      {o.questions.map((q, i) => (
        <details key={q}>
          <summary>{i ? "After dinner" : "Neutral occasion"}</summary>
          <p>{q}</p>
        </details>
      ))}
      <div className="brPreview">
        <small>{o.surfaces.join(" · ")}</small>
        <strong>{o.planned} new responses</strong>
        <small>
          {o.rounds} rounds per platform · {o.session} · Alternating order
        </small>
        {o.controls.length > 0 && (
          <small>Controls · {o.controls.join(" · ")}</small>
        )}
        <p>
          Compare explicit Torrié picks by platform and track Grind separately.
          Use fresh conversations and keep account settings fixed. Pause on
          incompatible recommendations.
        </p>
      </div>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (!actions || saving) return;
          save(true);
          fail("");
          try {
            const res = await post(
              "/api/projects/" + actions.project + "/occasion-study",
              { basis: d.basis, approved: true },
            );
            if (!res.ok)
              throw Error(
                "Review the latest design before starting a new study.",
              );
            await actions.created((await res.json()).id);
          } catch (e) {
            fail(
              e instanceof Error ? e.message : "Could not create the study.",
            );
          } finally {
            save(false);
          }
        }}
      >
        <label className="rpCheck">
          <input required type="checkbox" disabled={!actions} />I reviewed both
          questions and want a separate project. No searches run automatically.
        </label>
        <button disabled={!actions || saving} className="brLaunch">
          {saving ? "Creating…" : "Create occasion study"}
        </button>
        {error && <p role="alert">{error}</p>}
      </form>
    </div>
  );
}

export default function ContentExperiment({
  data: d,
  actions,
}: {
  data: ExperimentData;
  actions?: Actions;
}) {
  if ("platforms" in d)
    return (
      <section aria-label="Occasion results" className="rp dx br">
        <h2>Explicit picks · Neutral → After dinner</h2>
        {d.platforms.map((p) => (
          <div className="rpMetric" key={p.surface}>
            <b>{p.surface}</b>
            {(["Torrié", "Grind"] as const).map((name) => {
              const m = p[name];
              return (
                <div key={name} className="brScore">
                  <div>
                    <b>{name}</b>
                    <span>
                      {m.baseline.hits} → {m.variant.hits} of {m.baseline.n}
                    </span>
                  </div>
                  <small>
                    {m.gains} gains · {m.losses} losses · {m.ties} ties
                  </small>
                  <small>
                    Change {m.delta} points · 95% range{" "}
                    {m.change_interval.join(" to ")} points
                  </small>
                </div>
              );
            })}
          </div>
        ))}
        <small>{d.limits}</small>
      </section>
    );
  return (
    <section aria-label="Product content experiments" className="rp dx br">
      <small>
        {d.evidence} · {d.total} responses including controls
      </small>
      <h2>What the picks mentioned</h2>
      <p>
        Counts refer to explicit picks on the composting question. A single
        explanation can mention several features.
      </p>
      {d.observed.map((r) => (
        <details key={r.label}>
          <summary>{r.label}</summary>
          {(["Torrié", "Grind"] as const).map((b) => (
            <div key={b} className="brScore">
              <b>
                {b} ·{" "}
                {r[b].n ? r[b].slots.length + " of " + r[b].n : "No picks"}
              </b>
              <small>{r[b].slots.join(", ") || "No matched wording"}</small>
            </div>
          ))}
        </details>
      ))}
      <Occasion plan={d} actions={actions} />
      <div className="rpMetric">
        <h2>Test the two content changes locally</h2>
        <Review plan={d} actions={actions} />
      </div>
      <details>
        <summary>Evidence and publication limits</summary>
        {d.sources.map((s) => (
          <div key={s.url} className="brScore">
            <b>{s.label}</b>
            <p>{s.claim}</p>
            <small>{s.url}</small>
          </div>
        ))}
        <p>
          Confirm SKU-specific certification and one-off pricing before testing
          with real shoppers. Hold the link, price and other copy fixed. Measure
          explicit picks on new questions after verifying exposure.{" "}
          {d.paused && "Public storefront checks remain paused."}
        </p>
      </details>
    </section>
  );
}
