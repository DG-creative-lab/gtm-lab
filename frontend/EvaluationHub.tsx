import { ProgrammeStudy } from "./plugins/ai_visibility/Programme";
import { ObjectivesStudy } from "./plugins/ai_visibility/Objectives";
import { SelectionStudy } from "./plugins/ai_visibility/SelectionStudy";
import { ResearchStudy } from "./plugins/ai_visibility/ResearchStudy";
import { AutonomousStudy } from "./plugins/ai_visibility/Autonomous";
import { CampaignStudy } from "./plugins/ai_visibility/Orchestration";
import { Storefront } from "./plugins/ai_visibility/Storefront";
import { LandingStudy } from "./plugins/ai_visibility/LandingStudy";
import { HypothesisStudy } from "./plugins/ai_visibility/HypothesisStudy";
import { ReconciliationStudy } from "./plugins/ai_visibility/ReconciliationStudy";
import { FeedbackStudy } from "./plugins/ai_visibility/FeedbackStudy";
import type { Workspace } from "./workspace";
import { Evaluation } from "./plugins/ai_visibility/Evaluation";
import { Challenges } from "./plugins/ai_visibility/Challenges";

export default function EvaluationHub({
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
          ["resume", "Research restart"],
          ["programme", "Combined research"],
          ["objectives", "Research objectives"],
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
      {view === "programme" || view === "resume" ? (
        <ProgrammeStudy key={view} resume={view === "resume"} />
      ) : view === "objectives" ? (
        <ObjectivesStudy />
      ) : view === "selection" ? (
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
            Workflow checks cover completion and tool use. Review the answer
            separately for accuracy. Saved Terra studies stay separate from your
            project.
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
                      : row.state === "unscored" || row.state === "screened"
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
