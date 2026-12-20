import { useState } from "react";
import { ChevronRight, Activity } from "lucide-react";
import type { ModelCall, EvaluationRecord, Run, Feedback } from "./workspace";

export function Mark({ play = false }: { play?: boolean }) {
  const [replay, setReplay] = useState(0);
  const symbol = (
    <span className="mark" aria-hidden="true" key={replay}>
      <i />
      <i />
    </span>
  );
  return play ? (
    <button
      className="playMark"
      title="Replay the DEPT animation"
      aria-label="Replay the DEPT animation"
      onClick={() => setReplay((n) => n + 1)}
    >
      {symbol}
    </button>
  ) : (
    symbol
  );
}

export function totals(calls: ModelCall[]) {
  const measured = calls.filter((c) => c.input !== null && c.output !== null);
  return {
    peak: measured.length ? Math.max(...measured.map((c) => c.input!)) : null,
    input: measured.length ? measured.reduce((s, c) => s + c.input!, 0) : null,
    output: measured.length
      ? measured.reduce((s, c) => s + c.output!, 0)
      : null,
    partial: measured.length !== calls.length,
  };
}
export const fmt = (n: number | null) =>
  n === null ? "—" : n.toLocaleString("en-GB");

export function Investigation({
  calls,
  expanded = false,
  running = false,
}: {
  calls?: ModelCall[];
  expanded?: boolean;
  running?: boolean;
}) {
  if (!calls?.length) return null;
  const stats = totals(calls);
  const hasSummary = calls.some((c) => c.summary);
  return (
    <details className="investigation" open={expanded || running}>
      <summary>
        <ChevronRight className="disclose" />
        <Activity />
        <b>{hasSummary ? "Reasoning summary" : "Model activity"}</b>
        <span>
          {calls.length} {calls.length === 1 ? "request" : "requests"} ·{" "}
          {fmt(stats.peak)} peak input
        </span>
      </summary>
      <div className="investBody">
        {hasSummary && (
          <section className="summaries">
            {calls.map(
              (c) =>
                c.summary && (
                  <div key={c.step}>
                    <small>OpenAI summary · Request {c.step}</small>
                    <Prose text={c.summary} />
                  </div>
                ),
            )}
          </section>
        )}
        {!hasSummary && !running && (
          <p className="sub">
            The provider returned no written summary for this turn.
          </p>
        )}
        <div className="usageGrid">
          <b>Request</b>
          <b>Input</b>
          <b>Output</b>
          <b>Elapsed</b>
          {calls.map((c) => (
            <div className="usageRow" key={c.step}>
              <span>{c.step}</span>
              <span>{fmt(c.input)}</span>
              <span>{fmt(c.output)}</span>
              <span>{(c.elapsed_ms / 1000).toFixed(1)}s</span>
            </div>
          ))}
          <div className="usageRow totalRow">
            <b>{stats.partial ? "Known" : "Total"}</b>
            <b>{fmt(stats.input)}</b>
            <b>{fmt(stats.output)}</b>
            <b />
          </div>
        </div>
        <small>
          Tokens per request. Input includes repeated context. Peak is the
          largest single input. Times run from the start of the turn.
        </small>
      </div>
    </details>
  );
}

// Render model text as React text nodes. Never interpret HTML or remote assets.
function inline(text: string) {
  return text
    .split(/(\*\*[^*]+\*\*|\[[^\]\n]+\]\(https:\/\/[^)\s]+\))/g)
    .map((bit, i) => {
      if (!(i % 2)) return bit;
      if (bit.startsWith("**"))
        return <strong key={i}>{bit.slice(2, -2)}</strong>;
      const [label, href] = bit.slice(1, -1).split("](");
      return (
        <a key={i} href={href} rel="noreferrer" target="_blank">
          {label}
        </a>
      );
    });
}
const cells = (line: string) =>
  line
    .trim()
    .replace(/^\||\|$/g, "")
    .split("|")
    .map((s) => s.trim());
export function Prose({ text }: { text: string }) {
  return (
    <div className="response">
      {text
        .trim()
        .split(/\n\s*\n/)
        .map((block, i) => {
          const lines = block.split("\n");
          if (
            lines.length > 2 &&
            lines[0].includes("|") &&
            cells(lines[1]).every((v) => /^:?-{2,}:?$/.test(v))
          ) {
            return (
              <div key={i} className="tableScroll">
                <table>
                  <thead>
                    <tr>
                      {cells(lines[0]).map((v, k) => (
                        <th key={k}>{inline(v)}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {lines.slice(2).map((line, j) => (
                      <tr key={j}>
                        {cells(line).map((v, k) => (
                          <td key={k}>{inline(v)}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          }
          return (
            <p key={i}>{inline(block.replace(/^#{1,4} (.+)$/gm, "**$1**"))}</p>
          );
        })}
    </div>
  );
}

const checkNames: Record<string, string> = {
  completed: "Completed",
  supported_decision: "Decision supported",
  evidence: "Evidence retrieved",
  unique_skills: "No repeated skills",
  unique_tools: "No repeated tools",
};
export function Trace({ record }: { record: EvaluationRecord }) {
  return (
    <div className="tracePane">
      <b>Workflow · {record.version}</b>
      <p className="sub">
        {Object.entries(record.workflow)
          .map(([k, v]) => (v ? "✓ " : "Check ") + (checkNames[k] || k))
          .join(" · ")}
      </p>
      <details>
        <summary>Trace · {record.steps.length} events</summary>
        {record.steps.map((s, i) => (
          <div className="traceEntry" key={i}>
            <span>{s.kind}</span>
            <span>{s.label.replaceAll("_", " ")}</span>
            <span>{s.ms} ms</span>
          </div>
        ))}
      </details>
    </div>
  );
}

export function TurnChecks({
  run,
  save,
}: {
  run: Run;
  save: (verdict: Feedback["verdict"], lesson: string | null) => Promise<void>;
}) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(false);
  const [lesson, setLesson] = useState(run.feedback?.lesson || "");
  const result = run.result,
    record = result?.evaluation;
  if (!record || !result) return null;
  const current = run.feedback?.verdict;
  const verdict =
    current === "ready"
      ? "Marked ready"
      : current === "revise"
        ? "Needs revision"
        : result.status !== "complete"
          ? "Incomplete"
          : record.output.notes.length
            ? "Review suggested"
            : "Awaiting review";
  const lessons = Object.entries(record.output.lessons);
  async function change(v: Feedback["verdict"]) {
    setBusy(true);
    setError(false);
    try {
      await save(v, v === "clear" ? null : lesson || null);
      if (v === "clear") setLesson("");
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }
  return (
    <details className="turnChecks">
      <summary>Evaluation · {verdict}</summary>
      <Trace record={record} />
      <b>Answer checks</b>
      {result.plugin?.startsWith("guided-case-") && (
        <p className="sub">
          {record.output.action
            ? "The decision check covers the next action, six paired tests, safeguards and permission to publish. Review the explanation separately."
            : record.output.rules
              ? "The wording was screened against the staging rule. Verify the decision before acting."
              : "Decision accuracy was not checked. The workflow checks above cover tool use and completion."}
        </p>
      )}
      {record.output.notes.map((note, i) => (
        <p key={i}>{note}</p>
      ))}
      <p className="sub">
        Local checks highlight risks. Only a reviewer can mark an answer ready.
      </p>
      {result.reminders && (
        <p>
          Method reminders used · {Object.keys(result.reminders).join(", ")}
        </p>
      )}
      {result.status === "complete" && /^[a-f0-9-]{36}$/i.test(run.id) && (
        <>
          {!!lessons.length && (
            <fieldset disabled={busy}>
              <legend>Optional reminder for future answers</legend>
              <label>
                <input
                  type="radio"
                  name={run.id}
                  checked={!lesson}
                  onChange={() => setLesson("")}
                />
                No reminder
              </label>
              {lessons.map(([code, text]) => (
                <label key={code}>
                  <input
                    type="radio"
                    name={run.id}
                    checked={lesson === code}
                    onChange={() => setLesson(code)}
                  />
                  {text}
                </label>
              ))}
              <p className="sub">
                Save with your verdict. Applies to the same chat, shopper,
                model, connection type and campaign version for up to 30 later
                turns.
              </p>
            </fieldset>
          )}
          <div className="filters">
            <button
              disabled={busy}
              aria-pressed={current === "ready"}
              onClick={() => change("ready")}
            >
              Mark ready
            </button>
            <button
              disabled={busy}
              aria-pressed={current === "revise"}
              onClick={() => change("revise")}
            >
              Needs revision
            </button>
            {current && current !== "clear" && (
              <button disabled={busy} onClick={() => change("clear")}>
                Clear review
              </button>
            )}
          </div>
          <p className="sub">
            Marking for revision excludes this turn from future chat context.
            Clearing the review restores normal recall and withdraws its
            reminder.
          </p>
          {error && (
            <p role="alert">
              Couldn’t save. Refresh to check the latest review.
            </p>
          )}
        </>
      )}
    </details>
  );
}
