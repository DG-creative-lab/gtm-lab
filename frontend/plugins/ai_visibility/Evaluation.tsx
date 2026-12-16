import {
  DecisionReview,
  matchingReview,
  type Judgment,
} from "./DecisionReview";
import { useState, useEffect } from "react";
import { ArrowDownToLine, ChevronRight, Check } from "lucide-react";
import { totals, Investigation, fmt, Prose } from "../../Investigation";
import type { ModelCall, SkillLoad, Count } from "../../workspace";
import { labels } from "./study";

type Trial = {
  n: number;
  role: "lead" | "analyst";
  shopper: string;
  question: string;
  expected: string[];
  missing: string[];
  tools: string[];
  skills: SkillLoad[];
  calls: ModelCall[];
  seconds: number;
  status: string;
  answer: string;
};
type RecordSet = {
  generated: string;
  model: string;
  synthetic: true;
  coverage: { rows: Count[]; reviewed: number; planned: number };
  runs: Trial[];
};
const titles = [
  "Retailer wording",
  "Price comparison",
  "Vertuo risk memo",
  "Retest plan",
  "Retailer wording",
  "Endorsement rate",
  "Missing observation",
  "Unknown machine",
];
const roles = { lead: "Ecommerce lead", analyst: "Analyst" };
export function Evaluation({ tools }: { tools: Record<string, string> }) {
  const [data, setData] = useState<RecordSet>();
  const [review, setReview] = useState<Judgment[]>([]);
  const [showDecision, setShowDecision] = useState(true);
  const [failed, setFailed] = useState(false);
  const [filter, setFilter] = useState("all");
  useEffect(() => {
    fetch("/terra-evaluation.json")
      .then(async (r) => {
        if (!r.ok) throw Error();
        const raw = await r.arrayBuffer();
        const record: RecordSet = JSON.parse(new TextDecoder().decode(raw));
        const items = await matchingReview(raw).catch(() => []);
        if (
          items.length === record.runs.length &&
          record.runs.every(
            (run, i) =>
              items[i]?.n === run.n && run.answer.includes(items[i].quote),
          )
        )
          setReview(items);
        setData(record);
      })
      .catch(() => setFailed(true));
  }, []);
  if (!data)
    return (
      <p role="status">
        {failed ? "Couldn’t open this evaluation." : "Opening evaluation…"}
      </p>
    );
  const runs = data.runs.filter((r) => filter === "all" || r.role === filter);
  const quality = showDecision && review.length > 0;
  const revise = runs.filter((r) => review.find((j) => j.n === r.n)?.revision);
  const calls = runs.flatMap((r) => r.calls);
  const usage = totals(calls);
  const limit = Math.max(
    ...data.runs.map((r) => totals(r.calls).input ?? 0),
    1,
  );
  const met = runs.filter(
    (r) => !r.missing.length && r.status === "complete",
  ).length;
  return (
    <section className="evaluation">
      <div className="evalMeta">
        <span>GRIND / SYNTHETIC STUDY</span>
        <span>
          {new Date(data.generated).toLocaleDateString("en-GB", {
            day: "numeric",
            month: "short",
            year: "numeric",
            timeZone: "UTC",
          })}
        </span>
      </div>
      <h1>
        {quality ? "Can we act on Terra’s advice?" : "How Terra investigated"}
      </h1>
      <p className="sub">
        Eight independent chats with GPT-6.1 Terra. The model calls are real.
        The {data.coverage.reviewed} sample labels across two fictional surfaces
        are invented for this test.
      </p>
      {review.length ? (
        <div className="evalViews" role="group" aria-label="Evaluation view">
          <button aria-pressed={quality} onClick={() => setShowDecision(true)}>
            Decision review
          </button>
          <button
            aria-pressed={!quality}
            onClick={() => setShowDecision(false)}
          >
            Tools &amp; context
          </button>
        </div>
      ) : (
        <p className="sub">
          No matching decision review is available for this snapshot.
        </p>
      )}
      <div className="filters" role="group" aria-label="Filter questions">
        {[
          ["all", "All questions"],
          ["lead", "Ecommerce lead"],
          ["analyst", "Analyst"],
        ].map(([k, v]) => (
          <button
            key={k}
            aria-pressed={filter === k}
            onClick={() => setFilter(k)}
          >
            {v}
          </button>
        ))}
      </div>
      {quality ? (
        <>
          <div className="qualityVerdict">
            <div>
              <b>
                {runs.length - revise.length}/{runs.length}
              </b>{" "}
              <span>ready to act on</span>
            </div>
            {revise.length ? (
              <div>
                <strong>Revise the retest plan</strong>
                <p>
                  Confirm the edit went live and compare the same prompts before
                  judging any lift.
                </p>
                <button
                  onClick={() => {
                    const el = document.getElementById(
                      "review-4",
                    ) as HTMLDetailsElement | null;
                    if (el) {
                      el.open = true;
                      el.querySelector("summary")?.focus({
                        preventScroll: true,
                      });
                      el.scrollIntoView({ block: "start" });
                    }
                  }}
                >
                  See the proposed fix ↓
                </button>
              </div>
            ) : (
              <div>
                <strong>Keep the ranking open</strong>
                <p>
                  The two missing Original answers could put either surface
                  ahead. Terra correctly withheld a winner.
                </p>
              </div>
            )}
          </div>
          <p className="sub">
            Retrospective AI review. An answer is ready when its claims match
            the supplied evidence, it states the limits and the requested
            decision can be taken with the safeguards given. No independent
            human rating.
          </p>
        </>
      ) : (
        <>
          <div className="evalTotals">
            {[
              [met + "/" + runs.length, "Tool checks"],
              [fmt(usage.input), "Input tokens"],
              [fmt(usage.output), "Output tokens"],
              [fmt(usage.peak), "Peak input"],
            ].map(([value, label]) => (
              <div key={label}>
                <b>{value}</b>
                <small>{label}</small>
              </div>
            ))}
          </div>
          <p className="sub">
            A tool check passes when a completed answer used all expected tools.
            It measures selection only. Peak input is the largest single request
            across the {calls.length} calls shown.
          </p>
        </>
      )}
      <div className="evalLegend">
        <b>Investigation</b>
        <span>{quality ? "Decision" : "Input tokens per chat"}</span>
      </div>
      {runs.map((r) => {
        const total = totals(r.calls);
        const item = quality ? review.find((j) => j.n === r.n) : undefined;
        return (
          <details
            id={"review-" + r.n}
            className={item ? "trial reviewed" : "trial"}
            key={String(quality) + r.n}
          >
            <summary>
              <ChevronRight className="disclose" />
              <div>
                <b>{titles[r.n - 1]}</b>
                <small>
                  {roles[r.role]} · {r.shopper}
                </small>
              </div>
              {item ? (
                <span
                  className={item.revision ? "editDecision" : "readyDecision"}
                >
                  {item.revision ? "Revise" : "Ready"}
                </span>
              ) : (
                <>
                  <svg
                    className="evalBar"
                    viewBox="0 0 200 8"
                    preserveAspectRatio="none"
                    aria-hidden="true"
                  >
                    <rect width="200" height="8" rx="4" fill="var(--line)" />
                    <rect
                      width={(200 * (total.input ?? 0)) / limit}
                      height="8"
                      rx="4"
                      fill="var(--accent)"
                    />
                  </svg>
                  <b className="evalNum">{fmt(total.input)}</b>
                </>
              )}
            </summary>
            <div className="trialContent">
              <p className="question">{r.question}</p>
              {item ? (
                <DecisionReview item={item} />
              ) : (
                <>
                  <p className="sub">
                    {r.calls.length} requests · {fmt(total.output)} output
                    tokens · {r.seconds.toFixed(1)} seconds
                  </p>
                  <h4>Tools in order</h4>
                  <p>{r.tools.map((t) => tools[t] || t).join(" → ")}</p>
                  <h4>Skills loaded</h4>
                  {r.skills.map((s) => (
                    <div className="skillLine" key={s.id}>
                      <span>{s.label}</span>
                      <small>
                        {s.tool
                          ? "After “" + (tools[s.tool] || s.tool) + "”"
                          : "Requested by Terra"}
                      </small>
                    </div>
                  ))}
                  <div className="checkLine">
                    {!r.missing.length && <Check />}Expected tools ·{" "}
                    {r.expected.map((t) => tools[t] || t).join(", ")}
                  </div>
                  <Investigation
                    calls={r.calls}
                    expanded={r.calls.some((c) => !!c.summary)}
                  />
                </>
              )}
              <h4>Terra’s answer</h4>
              <Prose text={r.answer} />
            </div>
          </details>
        );
      })}
      <h3>What the matched pair shows</h3>
      <p>
        Both roles asked the same wording question. Terra tested the copy and
        checked the sources in both chats. The analyst answer included a source
        link and more detail. A single pair can’t establish a consistent
        difference between roles.
      </p>
      <details className="fixture">
        <summary>
          Inspect the synthetic inputs · {data.coverage.reviewed} of{" "}
          {data.coverage.planned} planned labels
        </summary>
        {data.coverage.rows.map((r) => (
          <div key={r.surface + r.case}>
            <b>
              {r.surface} · {r.shopper}
            </b>
            <p>
              {Object.entries(r.labels)
                .map(([k, v]) => labels[k] + " × " + v)
                .join(", ")}{" "}
              · {r.planned - r.reviewed} missing
            </p>
          </div>
        ))}
      </details>
      {quality && (
        <a className="download" href="/terra-review.json" download>
          <ArrowDownToLine />
          Download decision review
        </a>
      )}
      <a className="download" href="/terra-evaluation.json" download>
        <ArrowDownToLine />
        Download evaluation JSON
      </a>
    </section>
  );
}
