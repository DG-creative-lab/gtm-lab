import { useEffect, useState } from "react";
import type { Report } from "../../workspace";
import { labels } from "./study";

type Plan = {
  remaining: string[];
  changed: boolean;
  decision: string;
  evidence: string[];
};
export const researchLabels: Record<string, string> = {
  saved_safety: "Saved safety evidence",
  saved_scope: "Saved brief",
  saved_fit: "Saved shopper fit",
  saved_claims: "Saved product claims",
  saved_identity: "Saved retail records",
  saved_baseline: "Saved shopper baseline",
  saved_schedule: "Saved platform coverage",
  saved_uncertain: "Saved ambiguous response",
  saved_diagnosis: "Saved shortlist analysis",
  saved_destination: "Saved destination check",
  saved_feed: "Saved feed status",
  scope_audit: "Campaign scope",
  answer_audit: "Shopper evidence",
  source_audit: "Product evidence",
  destination_audit: "Destination evidence",
  check_waitrose: "Waitrose",
  check_peeko: "Peeko",
  check_ocado: "Ocado",
  directory: "All Decaf directory",
  shared_page: "Shared page",
  decaf_page: "House Decaf link",
  regular_page: "Regular House control",
  repeat_shared: "Repeat shared page",
};
export type Autonomy = {
  mode?: string;
  scope?: { parent?: string };
  snapshot: string;
  plans: Plan[];
  budget: number;
  shopper: string;
  dataset?: string;
};
type TraceProps = {
  data: Autonomy;
  tools: Record<string, string>;
  events: { tool: string; result: Report }[];
  report?: Report;
  decision?: () => void;
  show?: (id: string) => void;
  showRecord?: (slot: string) => void;
};
type Counts = {
  surface: string;
  reviewed: number;
  planned: number;
  labels: Record<string, number>;
};

export function AutonomousTrace({
  data,
  events,
  tools,
  report,
  decision,
  show,
  showRecord,
}: TraceProps) {
  const final = data.plans.at(-1);
  const label = (id: string) =>
    tools[id] ||
    id.replace(
      /^check_(waitrose|ocado|peeko)_(\d+)$/,
      (_, site: string, n: string) =>
        site[0].toUpperCase() + site.slice(1) + " listing " + n,
    );
  const list = (ids: string[]) => ids.map(label).join(" → ");
  const changes = data.plans.filter((p) => p.changed).length;
  const checkedStage = events.find(
    (event) => event.tool === "review_campaign_decision",
  )?.result.stage;
  return (
    <section className="campaignPath" aria-label="Autonomous campaign">
      <div className="evalMeta">
        <span>
          {data.mode === "resume"
            ? "RESUMED RESEARCH"
            : data.mode === "programme"
              ? "COMBINED RESEARCH"
              : data.mode === "objectives"
                ? "RESEARCH OBJECTIVES"
                : data.mode === "selection"
                  ? "RETAIL SOURCE SELECTION"
                  : data.mode === "research"
                    ? "PUBLIC PRODUCT RESEARCH"
                    : "AUTONOMOUS CAMPAIGN"}
        </span>
        <span>
          {events.length} of {data.budget} checks · {changes} plan{" "}
          {changes === 1 ? "revision" : "revisions"}
        </span>
      </div>
      {data.dataset && (
        <p>
          <strong>{data.dataset}</strong>
        </p>
      )}
      {data.plans.length > 0 && (
        <>
          <h3>Initial plan</h3>
          <p>{list(data.plans[0].remaining)}</p>
        </>
      )}
      <ol className="planHistory">
        {data.plans.map((p, i) => {
          if (!p.remaining.length) return null;
          const e = events[i],
            r = e?.result;
          const counts =
            e?.tool === "inspect_coverage"
              ? (r?.rows as unknown as Counts[])
              : undefined;
          return (
            <li key={i}>
              <div>
                {p.changed && (
                  <p>
                    <b>Revised plan</b> · {list(p.remaining)}
                  </p>
                )}
                <details
                  open={
                    i === 0 ||
                    !!r?.leading ||
                    !!r?.copy ||
                    !!r?.target ||
                    !!r?.site
                  }
                >
                  <summary>
                    {label(p.remaining[0])}
                    {!e ? " · Interrupted" : ""}
                  </summary>
                  {r?.site && (
                    <small>
                      {r.objective} · {r.basis}
                    </small>
                  )}
                  {r && (
                    <p>
                      {r.leading?.title ||
                        (r.answer.length > 400
                          ? r.answer.slice(0, 397) + "…"
                          : r.answer)}
                    </p>
                  )}
                  {r?.gap !== undefined && (
                    <small>{2 - r.gap} of 2 retailer matches</small>
                  )}
                  {Object.entries(r?.added || {}).map(([id, url]) => (
                    <small key={id}>
                      <a href={url} target="_blank" rel="noreferrer">
                        {label(id)} · new lead ↗
                      </a>
                    </small>
                  ))}
                  {(r?.target || r?.site) && r.url && r.at && (
                    <>
                      <small>
                        <a href={r.url} target="_blank" rel="noreferrer">
                          {r.site ? "Open source ↗" : "Open product page ↗"}
                        </a>{" "}
                        · {r.at.slice(0, 19).replace("T", " ")} UTC
                      </small>
                      {r.offer && (
                        <small>
                          {r.offer.sku} ·{" "}
                          {r.offer.price
                            ? r.offer.price + " " + r.offer.currency
                            : "Price unknown"}{" "}
                          · {r.offer.stock.replaceAll("_", " ")}
                        </small>
                      )}
                      {r.digest && (
                        <small title={r.digest}>
                          HTML SHA-256 · {r.digest.slice(0, 16)}
                        </small>
                      )}
                    </>
                  )}
                  {counts?.map((c) => (
                    <p key={c.surface}>
                      {c.surface} · {c.reviewed}/{c.planned} reviewed ·{" "}
                      {c.planned - c.reviewed} pending
                      {Object.entries(c.labels).map(([k, v]) => (
                        <span key={k}>
                          {" "}
                          · {v} {labels[k] || k}
                        </span>
                      ))}
                    </p>
                  ))}
                  {r?.copy && (
                    <p>
                      Current · {r.copy[0]}
                      <br />
                      Proposed · {r.copy[1]}
                    </p>
                  )}
                  {r?.leading && (
                    <>
                      <p>{r.leading.signal}</p>
                      <p>{r.leading.rival}</p>
                      <p>{r.leading.stop}</p>
                      {showRecord &&
                        r.leading.records?.map((record) => (
                          <button
                            key={record.slot}
                            onClick={() => showRecord(record.slot)}
                          >
                            Open supporting answer · {record.task} →
                          </button>
                        ))}
                      {!r.leading.records?.length && (
                        <p>
                          Run a new campaign review to link the supporting
                          records.
                        </p>
                      )}
                    </>
                  )}
                </details>
                {r && (
                  <small>
                    {final?.evidence.includes(e.tool) && report
                      ? "Cited in decision"
                      : "Checked"}
                    {p.remaining.length > 1
                      ? " · Then " + list(p.remaining.slice(1))
                      : ""}
                  </small>
                )}
              </div>
            </li>
          );
        })}
      </ol>
      {!report && checkedStage && decision && (
        <div className="handoff">
          <p>Staging status at review · {checkedStage}</p>
          <button onClick={decision}>Open current decision →</button>
        </div>
      )}
      {report && (
        <div className="handoff">
          <strong>
            {report.owner} · {report.title}
          </strong>
          {final?.changed && <p>Stopped before the remaining checks.</p>}
          {report.stage && <p>Staging at review · {report.stage}</p>}
          {decision && report.stage && (
            <button onClick={decision}>Open current decision →</button>
          )}
          <small>Read-only · Snapshot {data.snapshot.slice(0, 12)}</small>
        </div>
      )}
    </section>
  );
}

type Trial = {
  model: string;
  requests: number;
  question: string;
  checks: Record<string, boolean>;
  autonomy: Autonomy;
  events: TraceProps["events"];
  report: Report;
  comparison: {
    case: string;
    decision: string;
    reference: string;
    expected: string;
    reads: string[];
    plans: Plan[];
  }[];
};

export function AutonomousStudy({ tools }: { tools: Record<string, string> }) {
  const [data, set] = useState<Trial>(),
    [error, fail] = useState(false),
    [tab, select] = useState("Live trial");
  useEffect(() => {
    fetch("/autonomous-study.json")
      .then((r) => {
        if (!r.ok) throw new Error();
        return r.json();
      })
      .then(set)
      .catch(() => fail(true));
  }, []);
  if (!data)
    return (
      <p role="status">
        {error ? "Couldn’t load this trial." : "Loading campaign…"}
      </p>
    );
  const checks = Object.entries(data.checks);
  return (
    <section className="evaluation campaignPath">
      <div className="evalMeta">
        <span>RILLFOLD · UK</span>
        <span>{data.model} · Saved trial</span>
      </div>
      <h1>Is it time to test a clearer listing?</h1>
      <p>
        The book sleeve’s dimensions check out. Two of three synthetic answers
        have been reviewed. The agent asked the ecommerce lead to collect the
        third before testing the change.
      </p>
      <div className="evalTotals">
        {[
          [data.requests + " / 5", "Model requests"],
          [data.events.length + " / 4", "Tools used"],
          [
            checks.filter(([, v]) => v).length + " / " + checks.length,
            "Checks passed",
          ],
          [
            data.autonomy.plans.filter((p) => p.changed).length,
            "Plan revisions",
          ],
        ].map(([v, k]) => (
          <div key={k}>
            <b>{v}</b>
            <small>{k}</small>
          </div>
        ))}
      </div>
      <div className="filters" role="group" aria-label="Planning trial">
        {["Live trial", "Changed evidence", "Scoring"].map((t) => (
          <button key={t} aria-pressed={tab === t} onClick={() => select(t)}>
            {t}
          </button>
        ))}
      </div>
      {tab === "Live trial" ? (
        <>
          <div className="handoff">
            <strong>Operator request</strong>
            <p>{data.question}</p>
          </div>
          <p className="sub">
            The model chose the checks, decision and supporting evidence. The
            app validated the decision and supplied the wording. It kept the
            original sequence in this single trial.
          </p>
          <AutonomousTrace
            data={data.autonomy}
            events={data.events}
            tools={tools}
            report={data.report}
          />
          <p>{data.report.answer}</p>
          <p>
            {data.report.slot} · {data.report.prompt}
          </p>
        </>
      ) : tab === "Changed evidence" ? (
        <>
          <h3>How the offline policy adapted</h3>
          <p>
            Each case changes one condition of the same fictional campaign. The
            offline planner and the existing coordinator ran separately. These
            comparisons use no model requests.
          </p>
          {data.comparison.map((r) => (
            <div key={r.case} className="step">
              <span>
                {r.decision === r.reference && r.decision === r.expected
                  ? "Agreed"
                  : "Review"}
              </span>
              <div>
                <b>
                  {r.case} · {r.decision}
                </b>
                <p>{r.reads.map((k) => tools[k] || k).join(" → ")}</p>
                <small>
                  Coordinator · {r.reference} · Expected · {r.expected}
                </small>
              </div>
            </div>
          ))}
        </>
      ) : (
        <>
          <p>
            The criteria were recorded before the model ran. The coordinator was
            withheld from the agent. Both workflows use the same underlying
            tools, so agreement alone cannot establish accuracy.
          </p>
          {checks.map(([name, ok]) => (
            <div key={name} className="step">
              <span>{ok ? "Pass" : "Miss"}</span>
              <b>{name}</b>
            </div>
          ))}
          <p className="sub">
            The live trial tested independent selection. Only the offline
            comparisons demonstrate a change of plan under different evidence.
          </p>
        </>
      )}
    </section>
  );
}
