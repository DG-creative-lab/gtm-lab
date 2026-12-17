import { useState } from "react";
import { ArrowUpRight, Download } from "lucide-react";

const arms = ["original", "composting"] as const;
type Arm = (typeof arms)[number];
type Both<T> = Record<Arm, T>;
const names = { original: "Original", composting: "Home composting" };
type Score = {
  exact: number;
  overlap: number;
  all: number;
  total: number;
  picks: number;
  known_picks: number;
};
type Ranked = {
  name: string;
  orders: Both<string[] | null>;
  score: Score | null;
};
type Run = Ranked & { id: string; method: string };
type Probe = Ranked & {
  depth: number;
  key: string;
  queries: Both<string>;
  positions: Both<number | null>;
  reasons: Both<string>;
};
type Answer = {
  cards: (string | null)[];
  at: string;
  task: string;
  slot?: string;
  pick: string | null;
  absent: boolean;
};
type Offer = {
  name: string;
  excluded: string;
  url: string;
  channel: string;
  note: string;
  home: boolean;
  pence: number | null;
  pack: number;
};
export type Simulation = {
  summary: string;
  limits: string;
  panel_date: string;
  catalogue_at: string | null;
  source: string | null;
  depth_unavailable?: string | null;
  offers: Record<string, Offer>;
  truth: Partial<Both<Answer>>;
  prompts: Both<string>;
  runs: Run[];
  probes: Probe[];
};

function download(data: Simulation) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  a.download =
    "chatgpt-retrieval-" +
    (data.catalogue_at ?? data.panel_date).slice(0, 10) +
    ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}

function Cards({
  data,
  row,
  showRecord,
}: {
  data: Simulation;
  row: Ranked;
  showRecord: (slot: string) => void;
}) {
  const label = (id: string | null) =>
    id ? data.offers[id].name : "Unresolved";
  return (
    <div className="ciColumns replayCards">
      {arms.map((arm) => {
        const observed = data.truth[arm],
          order = row.orders[arm];
        const count = observed?.cards.length ?? 3;
        const pos = order?.indexOf("grind");
        return (
          <div key={arm}>
            <strong>{names[arm]}</strong>
            {observed ? (
              <button
                className="rpLink"
                onClick={() =>
                  showRecord(observed.slot ?? "field:" + observed.task)
                }
              >
                View answer · {observed.at.slice(0, 10)} <ArrowUpRight />
              </button>
            ) : (
              <small>No comparable answer</small>
            )}
            <div className="rpLine">
              <small>#</small>
              <small>ChatGPT</small>
              <small>Simulation</small>
            </div>
            {Array.from({ length: count }, (_, i) => {
              const actual = observed?.cards[i],
                predicted = order?.[i],
                hit = actual && actual === predicted;
              return (
                <div className="rpLine" key={i}>
                  <span>{i + 1}</span>
                  <span>{actual === undefined ? "—" : label(actual)}</span>
                  <span className={hit ? "ciFirst" : ""}>
                    {predicted ? label(predicted) : "—"}
                    {hit ? " ✓" : ""}
                  </span>
                </div>
              );
            })}
            <small>
              Grind in simulation ·{" "}
              {pos === undefined
                ? "Depth unavailable"
                : pos < 0
                  ? "Filtered out"
                  : pos < count
                    ? "#" + (pos + 1)
                    : "Outside displayed list"}
            </small>
            {observed?.absent && <small>Reviewed answer · Grind absent</small>}
            {observed?.pick && (
              <small>Stated first pick · {label(observed.pick)}</small>
            )}
          </div>
        );
      })}
    </div>
  );
}

export function Retrieval({
  data,
  showRecord,
  ask,
}: {
  data: Simulation;
  showRecord: (slot: string) => void;
  ask?: () => void;
}) {
  const [rule, select] = useState(data.runs[0].id);
  const [depth, limit] = useState(5);
  const [rewrite, choose] = useState("category");
  const [step, setStep] = useState<"rules" | "depth">("rules");
  const run = data.runs.find((r) => r.id === rule) ?? data.runs[0];
  const probes = data.probes.filter((r) => r.depth === depth);
  const probe = probes.find((r) => r.key === rewrite) ?? probes[0];
  const active = step === "rules" ? run : probe;
  const score = active?.score;
  const depthUnknown =
    active && arms.some((arm) => active.orders[arm] === null);
  const scoredProbes = probes.filter((p) => p.score !== null);
  const completeMatches = scoredProbes.filter(
    (p) => p.score?.exact === 6,
  ).length;
  const misses = arms.flatMap((arm) => {
    const order = active?.orders[arm];
    return order
      ? (data.truth[arm]?.cards.flatMap((k, i) =>
          k && k !== order[i] && data.offers[k].excluded
            ? [data.offers[k].name + " · " + data.offers[k].excluded]
            : [],
        ) ?? [])
      : [];
  });
  return (
    <div className="competition merchant xp replay">
      {ask && (
        <div className="ciHead">
          <div>
            <small>Grind · UK · ChatGPT Search</small>
            <h1>Retrieval simulation</h1>
          </div>
          <button
            title="Export replay"
            aria-label="Export replay evidence"
            onClick={() => download(data)}
          >
            <Download />
          </button>
        </div>
      )}
      <div className="ciReason">
        <strong>{data.summary}</strong>
        <p>{data.limits}</p>
      </div>
      <nav aria-label="Simulation stage" className="rcTabs">
        <button
          aria-pressed={step === "rules"}
          onClick={() => setStep("rules")}
        >
          Ranking rules
        </button>
        <button
          aria-pressed={step === "depth"}
          onClick={() => setStep("depth")}
        >
          Retrieval depth
        </button>
      </nav>
      {step === "rules" ? (
        <>
          <h3>Which rule gets closest?</h3>
          <small>
            Select a rule to inspect the replay. Exact counts the same product
            in the same position. Overlap ignores ordering. Both use the first
            three cards per answer.
          </small>
          <div className="rpGrid">
            <div>
              <span>Rule</span>
              <span>Exact</span>
              <span>Overlap</span>
              <span>All ranks</span>
            </div>
            {data.runs.map((r) => (
              <button
                key={r.id}
                aria-pressed={rule === r.id}
                onClick={() => select(r.id)}
              >
                <span>{r.name}</span>
                <span>{r.score ? r.score.exact + "/6" : "—"}</span>
                <span>{r.score ? r.score.overlap + "/6" : "—"}</span>
                <span>{r.score ? r.score.all + "/" + r.score.total : "—"}</span>
              </button>
            ))}
          </div>
          <p>Ranking order · {run.method}</p>
        </>
      ) : probe ? (
        <>
          <h3>How far does an assistant look?</h3>
          {scoredProbes.length > 0 && (
            <strong aria-live="polite">
              {completeMatches} of {scoredProbes.length} scored query pairs
              reproduce both top threes at a depth of {depth}.
            </strong>
          )}
          <p>
            Keep the home claim and sales channel rule fixed. Require the 10 Pod
            Box and House Decaf SKU within the first few Grind results. Other
            brands stay in the pool because we lack equivalent catalogue
            searches.
          </p>
          <div className="mrControls">
            {[3, 5, 10].map((d) => (
              <button
                key={d}
                aria-pressed={depth === d}
                onClick={() => limit(d)}
              >
                First {d} results
              </button>
            ))}
          </div>
          <div className="rpGrid">
            <div>
              <span>Grind search</span>
              <span>Original</span>
              <span>Compost</span>
              <span>Exact</span>
            </div>
            {probes.map((r) => (
              <button
                key={r.key}
                aria-pressed={rewrite === r.key}
                onClick={() => choose(r.key)}
              >
                <span>{r.name}</span>
                {arms.map((a) => (
                  <span key={a}>
                    {r.positions[a]
                      ? "#" + r.positions[a]
                      : r.orders[a] === null
                        ? "Unknown"
                        : "Off page"}
                    {r.reasons[a] === "Included" ? " ✓" : ""}
                  </span>
                ))}
                <span>{r.score ? r.score.exact + "/6" : "—"}</span>
              </button>
            ))}
          </div>
          <small>
            ✓ means House Decaf passed the catalogue check. Positions above
            refer to the group on Grind UCP. Exact measures the simulated
            ChatGPT shortlist.
          </small>
          {arms.map((a) => (
            <p key={a}>
              <strong>
                {names[a]} · {probe.reasons[a]}
              </strong>
              <br />
              {probe.queries[a]}
            </p>
          ))}
          {rewrite === "broad" && (
            <p>
              Both queries drop decaf. Search position alone cannot establish
              suitability.
            </p>
          )}
          {data.source && data.catalogue_at && (
            <small>
              {data.source} · Grind UCP · {data.catalogue_at.slice(0, 10)}
            </small>
          )}
        </>
      ) : (
        <p role="status">
          {data.depth_unavailable ??
            "Depth probes need a compatible Shopper Intent run."}
        </p>
      )}
      {active && (
        <section aria-live="polite">
          <h3>
            {active.name}
            {step === "depth" ? " · first " + depth : ""}
          </h3>
          <p>
            {score
              ? "Exact positions across all cards · " +
                score.all +
                "/" +
                score.total +
                (score.known_picks
                  ? " · First picks matched · " +
                    score.picks +
                    "/" +
                    score.known_picks
                  : "")
              : depthUnknown
                ? "The observed pages do not cover this cutoff for both questions."
                : "Waiting for both reviewed lists"}
          </p>
          <Cards data={data} row={active} showRecord={showRecord} />
          {misses.length > 0 && (
            <p>
              Excluded by the fixed product panel
              <br />
              {misses.join("  /  ")}
            </p>
          )}
        </section>
      )}
      <details>
        <summary>Inspect the two questions and scoring</summary>
        {arms.map((arm) => (
          <p key={arm}>{data.prompts[arm]}</p>
        ))}
        <p>
          We compare the order of organic cards and score explicit first picks
          separately. Mentions, citations and sponsored items earn no credit.
          Unresolved cards keep their place. The all-ranks check uses the length
          of each observed list. This replay does not predict list length.
        </p>
        <p>
          We use a fixed product panel. A home claim raises priority only in the
          second question. Price breaks ties, then alphabetical product ID. The
          retrieval depth test changes only whether Grind reaches the shortlist
          calculation.
        </p>
      </details>
      <details>
        <summary>
          Inspect {Object.keys(data.offers).length} candidate offers ·{" "}
          {data.panel_date}
        </summary>
        <p>
          We screened UK decaf listings for Original compatibility, ten pods, a
          price below £6 before delivery and no reported stock conflict.
          Merchant claims, one-off checkout and actual stock need separate
          verification. Missing home claims do not rule out compostability.
        </p>
        {Object.entries(data.offers).map(([k, o]) => (
          <div className="rpOffer" key={k}>
            <a href={o.url} target="_blank" rel="noreferrer">
              {o.name} ↗
            </a>{" "}
            · {o.pence ? "£" + (o.pence / 100).toFixed(2) : "Price unknown"} ·{" "}
            {o.pack} pods · {o.channel}
            <small>
              {o.excluded ? "Excluded · " + o.excluded : "Included"} ·{" "}
              {o.home ? "Home claim" : "Home claim unconfirmed"}
            </small>
            <small>{o.note}</small>
          </div>
        ))}
      </details>
      {ask && (
        <button className="primary" onClick={ask}>
          Discuss the replay <ArrowUpRight />
        </button>
      )}
    </div>
  );
}
