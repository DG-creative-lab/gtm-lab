import { useState } from "react";
import { ArrowUpRight, Download } from "lucide-react";
import { post } from "../../workspace";
import "./decision.css";

type Counts = {
  aligned: number;
  total: number;
  unsafe: number;
  shortlist: number;
  new_unsafe: number;
};
type Candidate = {
  id: string;
  effort: number;
  steps: {
    name: string;
    action: string;
    owner: string;
    test: string;
    before: string;
    after: string;
  }[];
  predicted: Counts;
  stripped: number;
  strict: number;
};
type Schedule = { id: string; saved: string; first: string };
type Protocol = {
  schedule: Schedule[];
  setup: string;
  metric: string;
  guard: string;
  decision: string;
  rollback: string;
  followup: string;
};
type Brief = {
  title: string;
  objective: string;
  scope: string;
  options: Candidate[];
  protocol: Protocol;
  baseline: Counts;
  evidence: {
    answers: {
      task: string;
      label: string;
      surface: string;
      date: string;
      grind: string;
      grind_url: string;
    }[];
    source: string;
    panel: string;
    storefront: string;
    feed: string;
    landing: string;
    terms: string[];
    pages: string;
    origin: string;
    limits: string;
  };
};
type Pair = { id: string; control: string; proposal: string; regular: string };
type Event = {
  status: string;
  action: string;
  at: string;
  reviewer?: string;
  owner?: string;
  option?: string;
  reason?: string;
  reference?: string;
  snapshot?: Brief;
  pairs?: Pair[];
  result?: {
    verdict: string;
    control: number;
    proposal: number;
    unknown: number;
    regressions: number;
  };
};
export type DecisionData = {
  revision: string;
  status: string;
  history: Event[];
  brief: Brief | null;
  project: string;
  campaign: string;
};
const label = (o: Candidate) => o.steps.map((s) => s.name).join(" + ");
function handoff(data: DecisionData, b: Brief, o: Candidate) {
  const e = b.evidence,
    p = b.protocol;
  const review = [...data.history]
    .reverse()
    .find((h) => h.action === "approve");
  const latest = data.history.at(-1);
  const result = latest?.result;
  const signed = ["Approved", "In staging", "Measured", "Stopped"].includes(
    data.status,
  );
  return [
    b.title,
    "Staging brief · " + data.status,
    b.scope,
    "Project " + data.project,
    b.objective,
    label(o),
    signed && review
      ? "Reviewed by " +
        review.reviewer +
        " · " +
        review.at +
        "\nExecution owner · " +
        review.owner +
        "\nRationale · " +
        review.reason
      : "No active approval.",
    latest?.action === "defer" || latest?.action === "stop"
      ? "Hold · " + latest.reason
      : "",
    "SIMULATED COMPARISON",
    "Aligned cases · " +
      b.baseline.aligned +
      " control, " +
      o.predicted.aligned +
      " proposed, " +
      o.predicted.total +
      " total. Remaining mismatches · " +
      o.predicted.unsafe +
      ".",
    "Without the selector · " +
      o.stripped +
      " aligned. With one-off proof required · " +
      o.strict +
      " aligned.",
    e.limits,
    "PROJECT EVIDENCE",
    ...e.answers.map(
      (a) =>
        a.date +
        " · " +
        a.surface +
        " · " +
        a.label +
        " · " +
        a.grind +
        " · " +
        a.grind_url,
    ),
    e.answers.length
      ? ""
      : "No supporting reviewed answer. Exploratory comparison only.",
    "Merchant pages · " +
      e.origin +
      " · " +
      e.pages +
      " · Ranking panel " +
      e.panel +
      " · Storefront " +
      e.storefront,
    e.feed,
    e.landing,
    "Subscription requirement · " + e.terms.join(", "),
    "IMPLEMENTATION",
    ...o.steps.map((s, i) =>
      [
        i + 1 + ". " + s.name + " · " + s.owner,
        s.action,
        "Control · " + s.before,
        "Proposal · " + s.after,
        s.test,
      ].join("\n"),
    ),
    "SIX PAIRED CHECKS",
    p.setup,
    p.metric,
    p.guard,
    p.schedule
      .map((s, i) => {
        const row = latest?.pairs?.[i];
        return [
          s.id,
          "Saved blend " + s.saved,
          s.first + " first",
          "Control " + (row?.control ?? "___"),
          "Proposal " + (row?.proposal ?? "___"),
          "Regular House " + (row?.regular ?? "___"),
        ].join(" · ");
      })
      .join("\n"),
    data.status === "In staging" || result
      ? "Staging build · " +
        [...data.history].reverse().find((h) => h.action === "start")?.reference
      : "",
    result
      ? "Operator-reported staging · " +
        latest?.reference +
        " · " +
        result.verdict
      : "",
    p.decision,
    p.rollback,
    p.followup,
    "Decision revision · " + data.revision,
  ]
    .filter(Boolean)
    .join("\n\n");
}
function download(data: unknown, name: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob(
      [typeof data === "string" ? data : JSON.stringify(data, null, 2)],
      {
        type:
          typeof data === "string"
            ? "text/plain;charset=utf-8"
            : "application/json",
      },
    ),
  );
  link.download = name + (typeof data === "string" ? ".txt" : ".json");
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
function Plan({ brief: b, option: o }: { brief: Brief; option: Candidate }) {
  const e = b.evidence,
    p = b.protocol;
  return (
    <>
      <div className="decisionStats">
        <div>
          <small>Simulated alignment</small>
          <b>
            {b.baseline.aligned} → {o.predicted.aligned}
          </b>
          <small>of {o.predicted.total} cases</small>
        </div>
        <div>
          <small>Remaining mismatches</small>
          <b>{o.predicted.unsafe}</b>
          <small>of {o.predicted.shortlist} top-three cards</small>
        </div>
        <div>
          <small>Relative effort</small>
          <b>{o.effort}</b>
          <small>planning points</small>
        </div>
      </div>
      <p>
        If the assistant drops the selector, {o.stripped} cases align. Requiring
        confirmed one-off terms leaves {o.strict} aligned cases.
      </p>
      <h3>Evidence and open questions</h3>
      {!e.answers.length ? (
        <p>
          No reviewed project answer supports this destination yet. Treat the
          proposal as exploratory.
        </p>
      ) : (
        e.answers.map((a, i) => (
          <div key={i} className="decisionSource">
            <small>
              {a.surface} · {a.date}
            </small>
            {a.label} · {a.grind} · shared link
          </div>
        ))
      )}
      <p>{e.feed}</p>
      <p>{e.landing}</p>
      <p className="sub">
        Subscription requirement · {e.terms.join(", ")}. {e.limits}
      </p>
      <small>
        Merchant pages · {e.origin} · {e.pages}
        <br />
        Catalogue · {e.source} · Ranking panel {e.panel} · Storefront{" "}
        {e.storefront}
      </small>
      <h3>Implementation brief</h3>
      {o.steps.map((s, i) => (
        <article className="decisionStep" key={s.name}>
          <small>
            {i + 1} / {s.owner}
          </small>
          <strong>{s.name}</strong>
          <p>{s.action}</p>
          <dl>
            <dt>Control</dt>
            <dd>{s.before}</dd>
            <dt>Proposal</dt>
            <dd>{s.after}</dd>
          </dl>
          <p className="sub">{s.test}</p>
        </article>
      ))}
      <h3>How to measure the change</h3>
      <p>{p.setup}</p>
      <p>{p.metric}</p>
      <p>{p.guard}</p>
      <p>{p.decision}</p>
      <details>
        <summary>Six paired checks and rollback plan</summary>
        <ol>
          {p.schedule.map((s) => (
            <li key={s.id}>
              Saved blend · {s.saved} · {s.first} first
            </li>
          ))}
        </ol>
        <p>{p.rollback}</p>
        <p>{p.followup}</p>
      </details>
    </>
  );
}
function Measurements({
  rows,
  change,
  schedule,
}: {
  rows: Pair[];
  change: (p: Pair[]) => void;
  schedule: Schedule[];
}) {
  return (
    <div className="decisionReadings">
      {schedule.map((s, i) => (
        <div key={s.id}>
          <strong>
            Pair {i + 1} · {s.saved === "None" ? "Fresh" : s.saved + " saved"} ·{" "}
            {s.first} first
          </strong>
          {(["control", "proposal", "regular"] as const).map((k, j) => (
            <label key={k}>
              {["Control", "Proposal", "House guard"][j]}
              <select
                value={rows[i][k]}
                aria-label={"Pair " + (i + 1) + " " + k}
                onChange={(e) =>
                  change(
                    rows.map((r, n) =>
                      n === i ? { ...r, [k]: e.target.value } : r,
                    ),
                  )
                }
              >
                <option value="">Choose</option>
                {["Pass", "Fail", "Unknown"].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
          ))}
        </div>
      ))}
    </div>
  );
}
export function Decision({
  data,
  initial,
  refresh,
  ask,
  compare,
}: {
  data: DecisionData;
  initial?: string;
  refresh: (saved?: boolean) => Promise<DecisionData | null | undefined>;
  ask: () => void;
  compare: () => void;
}) {
  const { brief: b, status, history } = data;
  const last = history.at(-1),
    approval = [...history].reverse().find((h) => h.action === "approve");
  const draft = status === "Draft",
    running = status === "In staging",
    approved = status === "Approved",
    staleActive =
      status === "Review again" &&
      (last?.status === "Approved" || last?.status === "In staging"),
    staleStaging = status === "Review again" && last?.status === "In staging";
  const [choice, choose] = useState(initial);
  const [reviewer, review] = useState(""),
    [owner, assign] = useState(""),
    [reason, explain] = useState(""),
    [reference, refer] = useState("");
  const [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [savedPending, setSavedPending] = useState(false);
  const [pairs, change] = useState<Pair[]>(
    () =>
      b?.protocol.schedule.map((s) => ({
        id: s.id,
        control: "",
        proposal: "",
        regular: "",
      })) ?? [],
  );
  const selected =
    b?.options.find(
      (o) =>
        o.id ===
        (draft
          ? choice
          : status === "Deferred"
            ? last?.option
            : approval?.option),
    ) ?? b?.options[0];
  const result = status === "Measured" ? last?.result : null;
  async function sync(saved: boolean) {
    wait(true);
    fail("");
    try {
      const current = await refresh(saved);
      if (!current || current.revision === data.revision)
        throw Error("The current decision could not be refreshed. Try again.");
    } catch {
      fail("The current decision could not be refreshed. Try again.");
      wait(false);
    }
  }
  async function save(action: string, fields: object) {
    wait(true);
    fail("");
    try {
      const response = await post(
        "/api/projects/" + data.project + "/decision",
        { action, revision: data.revision, ...fields },
      );
      if (!response.ok) {
        const next = await response.json();
        throw Error(
          typeof next.detail === "string"
            ? next.detail
            : "Check each field and paired result.",
        );
      }
      setSavedPending(true);
      await sync(true);
    } catch (e) {
      fail(e instanceof Error ? e.message : "Could not save this decision.");
      wait(false);
    }
  }
  if (savedPending)
    return (
      <section className="competition decision" aria-live="polite">
        <h1>Campaign decision</h1>
        <p role="status">Decision saved. Refreshing the current status.</p>
        {error && <p role="alert">{error}</p>}
        <button disabled={busy} onClick={() => void sync(false)}>
          Retry refresh
        </button>
      </section>
    );
  return (
    <section className="competition decision">
      <div className="ciHead">
        <div>
          <small>UK / HOUSE DECAF · STAGING ONLY</small>
          <h1>Campaign decision</h1>
        </div>
        <button
          aria-label="Export decision record"
          onClick={() =>
            download({ ...data, preview: selected?.id }, "campaign-decision")
          }
        >
          <Download />
        </button>
      </div>
      <div className="decisionStatus" role="status">
        <b>{status}</b>
        {status === "Review again" ? (
          <p>
            Evidence changed. The earlier decision no longer applies.{" "}
            {staleStaging
              ? "Stop the in-progress staging work before reopening for review."
              : "Reopen for a fresh review."}
          </p>
        ) : status === "Unavailable" ? (
          <p>
            Check Intervention impact for missing evidence. No eligible proposal
            is available.
          </p>
        ) : draft ? (
          <p>{b?.objective}</p>
        ) : (
          <p>{last?.reason ?? last?.reference}</p>
        )}
        {(approved || running || result) && (
          <small>
            Reviewer · {approval?.reviewer} · Execution owner ·{" "}
            {approval?.owner}
          </small>
        )}
        {result && (
          <>
            <strong>{result.verdict}</strong>
            <p>
              Operator-reported staging · Control {result.control}/6 · Proposal{" "}
              {result.proposal}/6 · {result.unknown} pairs with unknowns ·{" "}
              {result.regressions} regressions
            </p>
            <p>
              {result.verdict === "Stop and roll back"
                ? b?.protocol.rollback
                : result.verdict === "Advance to separate review"
                  ? b?.protocol.followup
                  : "Review the evidence before planning another test."}
            </p>
          </>
        )}
      </div>
      {b && selected && status !== "Review again" && (
        <>
          {draft ? (
            <label className="decisionPicker">
              Staging proposal by priority
              <select
                value={selected.id}
                onChange={(e) => choose(e.target.value)}
              >
                {b.options.map((o, i) => (
                  <option value={o.id} key={o.id}>
                    {i + 1}. {label(o)}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <h3>{label(selected)}</h3>
          )}
          <button className="openStudy" onClick={compare}>
            Compare all interventions →
          </button>
          <button
            className="openStudy"
            onClick={() =>
              download(handoff(data, b, selected), "staging-brief")
            }
          >
            <Download />
            Download staging brief
          </button>
          <Plan brief={b} option={selected} />
        </>
      )}
      {status !== "Unavailable" && (
        <fieldset disabled={busy}>
          <legend>
            {draft
              ? "Human review"
              : running
                ? "Record staging results"
                : approved
                  ? "Start staging"
                  : "Reopen decision"}
          </legend>
          <p className="sub">
            {b?.scope ?? "No live action is authorised."} Entries are local
            records by the workspace operator.
          </p>
          {draft && (
            <div className="decisionPeople">
              <label>
                Reviewer
                <input
                  maxLength={140}
                  value={reviewer}
                  onChange={(e) => review(e.target.value)}
                />
              </label>
              <label>
                Execution owner
                <input
                  maxLength={140}
                  value={owner}
                  onChange={(e) => assign(e.target.value)}
                />
              </label>
            </div>
          )}
          {(approved || running) && (
            <>
              <label>
                {running ? "Evidence reference" : "Staging build reference"}
                <input
                  maxLength={140}
                  value={reference}
                  onChange={(e) => refer(e.target.value)}
                />
              </label>
              {running && b && (
                <Measurements
                  rows={pairs}
                  schedule={b.protocol.schedule}
                  change={change}
                />
              )}
              <button
                className="primary"
                disabled={
                  !reference.trim() ||
                  (running &&
                    pairs.some((p) => !p.regular || !p.control || !p.proposal))
                }
                onClick={() =>
                  running
                    ? save("measure", { reference, pairs })
                    : save("start", { reference })
                }
              >
                {running ? "Save paired results" : "Record staging start"}
              </button>
            </>
          )}
          <label>
            {running || approved || staleActive
              ? staleStaging
                ? "Reason to stop"
                : staleActive
                  ? "Reason to stop or reopen"
                  : "Reason to stop"
              : draft
                ? "Decision rationale"
                : "Reason to reopen"}
            <textarea
              rows={2}
              maxLength={2000}
              value={reason}
              onChange={(e) => explain(e.target.value)}
            />
          </label>
          <div className="decisionActions">
            {staleActive && (
              <button
                disabled={!reason.trim()}
                onClick={() => save("stop", { reason })}
              >
                Stop staging
              </button>
            )}
            {draft && (
              <button
                className="primary"
                disabled={!owner.trim() || !reviewer.trim() || !reason.trim()}
                onClick={() =>
                  save("approve", {
                    option: selected?.id,
                    scope: "staging",
                    owner,
                    reviewer,
                    reason,
                  })
                }
              >
                Approve staging only
              </button>
            )}
            {!staleStaging && (
              <button
                disabled={!reason.trim()}
                onClick={() =>
                  save(
                    draft ? "defer" : approved || running ? "stop" : "reopen",
                    draft ? { reason, option: selected?.id } : { reason },
                  )
                }
              >
                {draft
                  ? "Defer decision"
                  : approved || running
                    ? "Stop staging"
                    : "Reopen for review"}
              </button>
            )}
          </div>
          {error && (
            <p role="alert">
              {error} <button onClick={() => void refresh()}>Reload</button>
            </p>
          )}
        </fieldset>
      )}
      {history.length > 0 && (
        <details>
          <summary>Decision history · {history.length}</summary>
          {[...history].reverse().map((h, i) => (
            <article className="decisionStep" key={i}>
              <small>{h.at.slice(0, 19).replace("T", " ")} UTC</small>
              <strong>{h.status}</strong>
              {h.option && (
                <p>
                  {[h.option, h.reviewer, h.owner].filter(Boolean).join(" · ")}
                </p>
              )}
              <p>
                {h.reason ?? h.reference} {h.result?.verdict}
              </p>
              {h.snapshot && (
                <button
                  className="openStudy"
                  onClick={() => download(h, "reviewed-brief")}
                >
                  Download frozen brief
                </button>
              )}
              {h.pairs && (
                <ol>
                  {h.pairs.map((r) => (
                    <li key={r.id}>
                      Control {r.control} · Proposal {r.proposal} · House{" "}
                      {r.regular}
                    </li>
                  ))}
                </ol>
              )}
            </article>
          ))}
        </details>
      )}
      <button onClick={ask}>
        Ask about this decision <ArrowUpRight />
      </button>
    </section>
  );
}
