import { useState } from "react";
import { ArrowUpRight } from "lucide-react";
import type { Workspace } from "../../workspace";

type Product = { name: string; url: string; pence: number; home: boolean };
type Review = Product & {
  sku: string;
  machine: string;
  via: string[];
  hold: string;
  note: string;
};
type Score = { exact: number; overlap: number; linked: number };
type Forecast = Record<string, string[]>;
type Trial = {
  summary: string;
  slots?: number;
  runs?: { id: string; name: string; original: Score; expanded: Score }[];
  questions: {
    id: string;
    label: string;
    prompt: string;
    at?: string;
    slot?: string;
    observed?: (string | null)[];
    forecasts?: { original: Forecast; expanded: Forecast };
  }[];
};
export type CandidateData = {
  reviewed: string;
  shortlist: string[];
  products: Review[];
  groups: Record<string, Product[]>;
  pending: { url: string; via: string[] }[];
  pending_count?: number;
  queries: Record<string, string>;
  indexes: Record<string, string>;
  digest: string;
  sealed_at: string;
  champion?: string;
  names?: Record<string, string>;
  replay?: Trial;
  fresh?: Trial;
};

function price(p: Product) {
  return "£" + (p.pence / 100).toFixed(2);
}

export function Candidates({
  data,
  show,
  showRecord,
  entries = [],
  ask,
  search,
}: {
  data: CandidateData;
  show: (id: string) => void;
  showRecord: (slot: string) => void;
  entries?: Workspace["entries"];
  ask?: (compare: boolean) => void;
  search?: () => void;
}) {
  const [mode, setMode] = useState<"list" | "replay" | "fresh">(
    data.replay ? "fresh" : "list",
  );
  const [rule, select] = useState(data.champion || "channel");
  const trial = mode === "list" ? undefined : data[mode];
  const run = trial?.runs?.find((r) => r.id === rule);
  const label = (id: string | null) =>
    id ? data.names?.[id] || id : "Unresolved";
  return (
    <div className="competition merchant xp replay">
      {ask && (
        <div className="ciHead">
          <div>
            <small>Grind · UK · Ten decaf pods · {data.reviewed}</small>
            <h1>Candidate discovery</h1>
          </div>
        </div>
      )}
      {data.replay && (
        <nav aria-label="Candidate evidence" className="rcTabs">
          <button
            aria-pressed={mode === "list"}
            onClick={() => setMode("list")}
          >
            Competitor list
          </button>
          <button
            aria-pressed={mode === "replay"}
            onClick={() => setMode("replay")}
          >
            Earlier answers
          </button>
          <button
            aria-pressed={mode === "fresh"}
            onClick={() => setMode("fresh")}
          >
            Fresh pair
          </button>
        </nav>
      )}
      {!trial ? (
        <>
          <h3>Four offers to track</h3>
          <p>
            Cover different sales channels and home-composting claims with four
            comparisons. Ties favour offers that enter more shopper scenarios,
            then lower price.
          </p>
          <div className="ciColumns">
            {Object.entries(data.groups).flatMap(([channel, group]) =>
              group
                .filter((p) => data.shortlist.includes(p.name))
                .map((p) => (
                  <div key={p.name}>
                    <small>
                      {channel} · {price(p)}
                    </small>
                    <a href={p.url} target="_blank" rel="noreferrer">
                      {p.name} ↗
                    </a>
                    <small>
                      {p.home ? "Home claim" : "Home claim unconfirmed"}
                    </small>
                  </div>
                )),
            )}
          </div>
          <h3>New competitors</h3>
          <p>
            These products came from saved category and search links. A listing
            does not confirm checkout.
          </p>
          {data.products.map((p) => (
            <div key={p.sku} className="rpOffer">
              <small>
                {p.via.join(" · ")} · SKU {p.sku}
              </small>
              <a href={p.url} target="_blank" rel="noreferrer">
                {p.name} ↗
              </a>{" "}
              · {price(p)}
              <p>
                <strong>
                  {p.hold ? "Held · " + p.hold : "Added to ranking"}
                </strong>{" "}
                · {p.note}
              </p>
            </div>
          ))}
          <details>
            <summary>All comparison offers by channel</summary>
            {Object.entries(data.groups).map(([k, group]) => (
              <div key={k}>
                <strong>{k}</strong>
                {group.map((p) => (
                  <p key={p.name}>
                    <a href={p.url} target="_blank" rel="noreferrer">
                      {p.name} ↗
                    </a>{" "}
                    · {price(p)}
                  </p>
                ))}
              </div>
            ))}
          </details>
          <details>
            <summary>
              Search routes · {data.pending_count ?? data.pending.length} links
              awaiting review
            </summary>
            {Object.entries(data.queries).map(([k, v]) => (
              <p key={k}>
                <strong>{k}</strong> · {v}
              </p>
            ))}
            {Object.entries(data.indexes).map(([k, v]) => (
              <p key={k}>
                <a href={v} target="_blank" rel="noreferrer">
                  {k} ↗
                </a>
              </p>
            ))}
            <p>
              Links are leads only. Category and search results can refer to the
              same product. Open Digital coverage and choose Find &amp; add
              sources to refresh.
            </p>
            {data.pending.map((p) => (
              <div
                key={p.url}
                className="rpOffer"
                style={{ overflowWrap: "anywhere" }}
              >
                <small>{p.via.join(" · ")}</small>
                <a href={p.url} target="_blank" rel="noreferrer">
                  {p.url} ↗
                </a>
              </div>
            ))}
            {search && (
              <button className="rpLink" onClick={search}>
                Digital coverage <ArrowUpRight />
              </button>
            )}
          </details>
        </>
      ) : (
        <>
          <div className="ciReason">
            <strong>{trial.summary}</strong>
            <p>
              {mode === "fresh"
                ? "Two first answers test the frozen panels. One pair cannot establish general accuracy."
                : "These answers informed the additions. Replay measures how the changes affect past results."}
            </p>
          </div>
          {run && (
            <>
              <h3>Did a larger catalogue change the order?</h3>
              <small>
                Original and expanded count exact positions. Overlap ignores
                order and compares the same two catalogues. Select a rule to
                inspect each forecast.
              </small>
              <div className="rpGrid">
                <div>
                  <span>Rule</span>
                  <span>Original</span>
                  <span>Expanded</span>
                  <span>Overlap</span>
                </div>
                {trial.runs?.map((r) => (
                  <button
                    key={r.id}
                    aria-pressed={r.id === rule}
                    onClick={() => select(r.id)}
                  >
                    <span>
                      {r.name}
                      {r.id === data.champion && <small> · Preselected</small>}
                    </span>
                    <span>
                      {r.original.exact}/{trial.slots}
                    </span>
                    <span>
                      {r.expanded.exact}/{trial.slots}
                    </span>
                    <span>
                      {r.original.overlap} → {r.expanded.overlap}
                    </span>
                  </button>
                ))}
              </div>
              <h3>{run.name}</h3>
              <p>
                Correct rank with expected link · {run.original.linked}/
                {trial.slots} → {run.expanded.linked}/{trial.slots}
              </p>
            </>
          )}
          <div className="ciColumns replayCards">
            {trial.questions.map((q) => {
              const slot = q.slot ?? (q.at ? "field:" + q.id : undefined);
              const row = slot
                ? entries.find((e) => e.slot === slot)
                : undefined;
              return (
                <div key={q.id}>
                  <strong>{q.label}</strong>
                  <button
                    className="rpLink"
                    onClick={() => (slot ? showRecord(slot) : show(q.id))}
                  >
                    {slot ? "View answer" : "Collect answer"} <ArrowUpRight />
                  </button>
                  {q.forecasts && (
                    <>
                      <small>Original forecast</small>
                      <p>{q.forecasts.original[rule].map(label).join(" → ")}</p>
                      <small>Expanded forecast</small>
                      <p>{q.forecasts.expanded[rule].map(label).join(" → ")}</p>
                      <small>Observed order</small>
                      {Array.from({ length: 3 }, (_, i) => {
                        const id = q.observed?.[i];
                        const m = row?.matches?.find(
                          (m) => m.role === "Recommended" && m.rank === i + 1,
                        );
                        return (
                          <p key={i}>
                            <b>{i + 1}.</b>{" "}
                            {id
                              ? label(id)
                              : m?.quote ||
                                (id === undefined
                                  ? "Missing"
                                  : "Unresolved")}{" "}
                            {id === null && m && (
                              <small>
                                Unresolved · check product identity{" "}
                                {m.link && (
                                  <a
                                    href={m.link}
                                    target="_blank"
                                    rel="noreferrer"
                                  >
                                    View listing ↗
                                  </a>
                                )}
                              </small>
                            )}
                          </p>
                        );
                      })}
                    </>
                  )}
                  <details>
                    <summary>Shopper question</summary>
                    <p>{q.prompt}</p>
                  </details>
                </div>
              );
            })}
          </div>
          <details>
            <summary>Scoring and freeze</summary>
            <p>
              Recognised counts named matches. Eligible also requires an offer
              admitted to the ranking pool. Every question contributes three
              organic positions, including missing or unresolved cards. Both
              arms use the same rules and tie breaks.
            </p>
            <small style={{ overflowWrap: "anywhere" }}>
              {data.sealed_at} · SHA-256 · {data.digest}
            </small>
          </details>
        </>
      )}
      {ask && (
        <button className="primary" onClick={() => ask(!!trial)}>
          {trial ? "Discuss coverage" : "Discuss the shortlist"}{" "}
          <ArrowUpRight />
        </button>
      )}
    </div>
  );
}
