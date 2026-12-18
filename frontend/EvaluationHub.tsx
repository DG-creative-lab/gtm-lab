import { SelectionStudy } from "./plugins/ai_visibility/SelectionStudy";
import { ResearchStudy } from "./plugins/ai_visibility/ResearchStudy";
import { AutonomousStudy } from "./plugins/ai_visibility/Autonomous";
import { CampaignStudy } from "./plugins/ai_visibility/Orchestration";
import { Storefront } from "./plugins/ai_visibility/Storefront";
import { LandingStudy } from "./plugins/ai_visibility/LandingStudy";
import { HypothesisStudy } from "./plugins/ai_visibility/HypothesisStudy";
import { ReconciliationStudy } from "./plugins/ai_visibility/ReconciliationStudy";
import { FeedbackStudy } from "./plugins/ai_visibility/FeedbackStudy";
import { useState } from "react";
import { Trace } from "./Investigation";
import type { Feedback, Run, Workspace } from "./workspace";
import { Evaluation } from "./plugins/ai_visibility/Evaluation";
import { Challenges } from "./plugins/ai_visibility/Challenges";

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

export function EvaluationHub({
  data,
  tools,
  view,
  choose,
  open,
}: {
  data: Workspace;
  tools: Record<string, string>;
  view: string;
  choose: (v: string) => void;
  open: (chat: string, id: string) => void;
}) {
  const s = data.checks;
  return (
    <>
      <div className="evalViews hubViews" role="group" aria-label="Evaluations">
        {[
          ["project", "Project runs"],
          ["selection", "Source selection"],
          ["research", "Live research"],
          ["autonomous", "Autonomous planning"],
          ["orchestration", "Campaign review"],
          ["hypotheses", "Hypothesis design"],
          ["landing", "Landing experiment"],
          ["storefront", "Storefront simulation"],
          ["reconciliation", "Reconciliation"],
          ["feedback", "Lesson test"],
          ["challenge", "Terra challenges"],
          ["terra", "First study"],
        ].map(([k, label]) => (
          <button key={k} aria-pressed={view === k} onClick={() => choose(k)}>
            {label}
          </button>
        ))}
      </div>
      {view === "selection" ? (
        <SelectionStudy />
      ) : view === "research" ? (
        <ResearchStudy />
      ) : view === "autonomous" ? (
        <AutonomousStudy tools={tools} />
      ) : view === "orchestration" ? (
        <CampaignStudy />
      ) : view === "storefront" ? (
        <Storefront />
      ) : view === "landing" ? (
        <LandingStudy simulate={() => choose("storefront")} />
      ) : view === "hypotheses" ? (
        <HypothesisStudy />
      ) : view === "reconciliation" ? (
        <ReconciliationStudy />
      ) : view === "feedback" ? (
        <FeedbackStudy />
      ) : view === "terra" ? (
        <Evaluation tools={tools} />
      ) : view === "challenge" ? (
        <Challenges />
      ) : (
        <section className="evaluation">
          <div className="evalMeta">
            <span>LOCAL PROJECT</span>
            <span>{data.project.name}</span>
          </div>
          <h1>Agent evaluation</h1>
          <p className="sub">
            Every new turn gets workflow checks and an answer review panel. The
            saved Terra studies are separate from your project.
          </p>
          <div className="evalTotals">
            {[
              [s.checked, "Runs checked"],
              [s.workflow, "Clean workflows"],
              [s.ready, "Marked ready"],
              [s.revise, "Needs revision"],
            ].map(([n, label]) => (
              <div key={label}>
                <b>{n}</b>
                <small>{label}</small>
              </div>
            ))}
          </div>
          <p className="sub">
            {s.flags} turns with review signals · {s.total - s.checked} earlier
            or unfinished turns without checks
          </p>
          <h3>Recent checks</h3>
          {!s.recent.length && (
            <p>
              Ask a question in chat to see your first run. Or explore the{" "}
              <button className="openStudy" onClick={() => choose("challenge")}>
                five Terra challenges →
              </button>
            </p>
          )}
          {s.recent.map((row) => (
            <button
              className="runLink"
              key={row.id}
              onClick={() => open(row.chat, row.id)}
            >
              <span>
                {row.title}
                <small>{row.created} UTC</small>
              </span>
              <span>
                {row.status !== "complete"
                  ? "Incomplete"
                  : row.verdict === "ready"
                    ? "Ready"
                    : row.verdict === "revise"
                      ? "Revise"
                      : row.state === "unscored"
                        ? "Awaiting review"
                        : "Check answer"}{" "}
                →
              </span>
            </button>
          ))}
          <h3>How reviews affect memory</h3>
          <p className="sub">
            Open Evaluation under a chat answer to review it. A revision removes
            that turn from future recall. You can save a short method reminder
            for the same context and withdraw it later. Reviews never count as
            consumer observations.
          </p>
        </section>
      )}
    </>
  );
}
