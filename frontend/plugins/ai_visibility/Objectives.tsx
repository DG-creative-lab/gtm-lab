import { useEffect, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import type { Report } from "../../workspace";
import { AutonomousTrace, researchLabels, type Autonomy } from "./Autonomous";

const actions = {
  capture: "Open response",
  coverage: "Open digital coverage",
  brief: "Review brief",
  selection: "Draft a reference check",
  research: "Draft a link check",
  merchant: "Open merchant readiness",
  matching: "Review product matches",
  campaign: "Draft campaign checks",
  refresh: "Refresh priorities",
};
export type Action = keyof typeof actions;
export type FollowUp = (route: Action, slot?: string) => void;
export type Priority = {
  key: string;
  question: string;
  why: string;
  finish: string;
  source: string;
  requires: string[];
  route: Action;
  slot?: string;
};

export function Agenda({
  report,
  follow,
  stale,
}: {
  report: Report;
  follow?: FollowUp;
  stale?: boolean;
}) {
  const agenda = report.agenda || [];
  return (
    <section className="campaignPath" aria-label="Research priorities">
      <div className="handoff">
        <strong>Campaign decision</strong>
        <p>{report.goal}</p>
        {stale && (
          <>
            <p>
              The project evidence has changed. Refresh the plan before
              continuing.
            </p>
            {follow && (
              <button onClick={() => follow("refresh")}>
                Refresh priorities <ArrowUpRight />
              </button>
            )}
          </>
        )}
      </div>
      {agenda.map((item, i) => {
        const waiting = item.requires.map(
          (key) => agenda.findIndex((x) => x.key === key) + 1,
        );
        return (
          <div className="step" key={item.key}>
            <span>
              {String(i + 1).padStart(2, "0")} ·{" "}
              {waiting.length ? "Waiting" : i === 0 ? "First" : "Ready"}
            </span>
            <div>
              <b>{item.question}</b>
              <p>{item.why}</p>
              <p>
                <strong>Next step</strong> · {item.finish}
              </p>
              <small>
                {researchLabels[item.source]}
                {waiting.length ? " · Requires " + waiting.join(", ") : ""}
              </small>
              {follow && !stale && !waiting.length && (
                <div className="filters">
                  {item.route === "selection" && (
                    <button onClick={() => follow("matching")}>
                      Review product matches <ArrowUpRight />
                    </button>
                  )}
                  <button onClick={() => follow(item.route, item.slot)}>
                    {actions[item.route]} <ArrowUpRight />
                  </button>
                </div>
              )}
            </div>
          </div>
        );
      })}
      <small>
        Research questions are proposals. Reassess the priorities after
        recording new evidence.
      </small>
    </section>
  );
}

type Trial = {
  status: string;
  requests: number;
  model: string;
  checks: Record<string, boolean>;
  report?: Report;
  message?: string;
  autonomy: Autonomy;
  events: { tool: string; result: Report }[];
};

export function ObjectivesStudy() {
  const [runs, set] = useState<Trial[]>(),
    [error, fail] = useState(false),
    [tab, choose] = useState("Research plan");
  useEffect(() => {
    fetch("/objectives-study.json")
      .then((r) => {
        if (!r.ok) throw new Error();
        return r.json();
      })
      .then(set)
      .catch(() => fail(true));
  }, []);
  if (!runs)
    return (
      <p role="status">
        {error
          ? "Couldn’t load the objective trials."
          : "Loading research objectives…"}
      </p>
    );
  const [first, second] = runs;
  const checks = Object.entries(second.checks);
  const run = tab === "First attempt" ? first : second;
  return (
    <section className="evaluation campaignPath">
      <div className="evalMeta">
        <span>FERNWICK · FICTIONAL UK CAMPAIGN</span>
        <span>{second.model} · Synthetic evidence</span>
      </div>
      <h1>What should we investigate first?</h1>
      <p>
        Fernwick wants more visibility for its 28 mm bottle cap. A reviewed
        answer recommended it to a 42 mm bottle owner. That mismatch takes
        priority over reach.
      </p>
      <div className="evalTotals">
        {[
          [first.requests, "First run requests"],
          [second.requests, "Diagnostic requests"],
          [second.report?.agenda?.length, "Questions"],
          [
            checks.filter(([, ok]) => ok).length + " / " + checks.length,
            "Diagnostic checks",
          ],
        ].map(([v, k]) => (
          <div key={k}>
            <b>{v}</b>
            <small>{k}</small>
          </div>
        ))}
      </div>
      <p>
        The first run failed its final citation check. A second run used a
        stricter answer format on the same campaign. Both used local evidence
        only.
      </p>
      <div
        className="filters"
        role="group"
        aria-label="Objective trial details"
      >
        {["Research plan", "First attempt", "Diagnostic trace", "Scoring"].map(
          (t) => (
            <button key={t} aria-pressed={t === tab} onClick={() => choose(t)}>
              {t}
            </button>
          ),
        )}
      </div>
      {tab === "Research plan" && second.report ? (
        <Agenda report={second.report} />
      ) : tab === "Scoring" ? (
        <>
          <p>
            The host identified gaps, enforced safety precedence and assigned
            actions. The model selected the order of checks, wrote the questions
            and ranked them within those constraints.
          </p>
          {checks.map(([label, ok]) => (
            <div className="step" key={label}>
              <span>{ok ? "Pass" : "Miss"}</span>
              <b>{label}</b>
            </div>
          ))}
          <p>
            These checks assess structure and evidence links. One diagnostic
            cannot establish accuracy on unfamiliar campaigns.
          </p>
          <a href="/objectives-study.json" download>
            Download both trial summaries ↓
          </a>
        </>
      ) : (
        <>
          {run.message && (
            <div className="handoff">
              <strong>No plan issued</strong>
              <p>{run.message} The rejected response was not retained.</p>
            </div>
          )}
          <AutonomousTrace
            data={run.autonomy}
            tools={researchLabels}
            events={run.events}
            report={run.report}
          />
        </>
      )}
    </section>
  );
}
