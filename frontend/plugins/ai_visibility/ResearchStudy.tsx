import { useEffect, useState } from "react";
import type { Report } from "../../workspace";
import { AutonomousTrace, researchLabels, type Autonomy } from "./Autonomous";

type Trial = {
  question: string;
  model: string;
  requests: number;
  checks: Record<string, boolean>;
  adapted: string[];
  autonomy: Autonomy;
  events: { tool: string; result: Report }[];
  report: Report;
};

export function ResearchStudy() {
  const [trial, set] = useState<Trial>(),
    [error, fail] = useState(false),
    [tab, choose] = useState("Findings");
  useEffect(() => {
    fetch("/research-study.json")
      .then((r) => {
        if (!r.ok) throw new Error();
        return r.json();
      })
      .then(set)
      .catch(() => fail(true));
  }, []);
  if (!trial)
    return (
      <p role="status">
        {error ? "Couldn’t load the research trial." : "Loading research…"}
      </p>
    );
  const checks = Object.entries(trial.checks);
  return (
    <section className="evaluation campaignPath">
      <div className="evalMeta">
        <span>GRIND · UK · 18 DEC 2026</span>
        <span>{trial.model} · Saved public reads</span>
      </div>
      <h1>Does the shared link point to Decaf?</h1>
      <p>
        Twice, the shared page listed House Decaf while its HTML buy link
        targeted regular House. The blend-specific page pointed to House Decaf.
      </p>
      <div className="evalTotals">
        {[
          [trial.requests + " / 5", "Model requests"],
          [trial.events.length + " / 4", "Public reads"],
          [trial.adapted.length, "New or reordered checks"],
          [
            checks.filter(([, v]) => v).length + " / " + checks.length,
            "Checks passed",
          ],
        ].map(([v, k]) => (
          <div key={k}>
            <b>{v}</b>
            <small>{k}</small>
          </div>
        ))}
      </div>
      <div className="filters" role="group" aria-label="Research details">
        {["Findings", "Agent trace", "Scoring"].map((t) => (
          <button key={t} aria-pressed={tab === t} onClick={() => choose(t)}>
            {t}
          </button>
        ))}
      </div>
      {tab === "Findings" ? (
        <>
          <div className="handoff">
            <strong>How the plan changed</strong>
            <p>
              The agent planned two page checks. After the first result
              challenged the working assumption, it added a repeat of the shared
              page. Both reads returned the same target.
            </p>
          </div>
          <h3>HTML buy target by request</h3>
          {trial.events.map(({ tool, result: r }, i) => (
            <div key={tool} className="step">
              <span>Read {i + 1}</span>
              <div>
                <b>
                  {researchLabels[tool]} →{" "}
                  {r.target === "regular"
                    ? "House · PODTRIAL-H"
                    : r.target === "decaf"
                      ? "House Decaf · PODTRIAL-D"
                      : "Unknown"}
                </b>
                <p>
                  <a href={r.url} target="_blank" rel="noreferrer">
                    Product page ↗
                  </a>{" "}
                  · {r.at?.slice(11, 19)} UTC
                </p>
              </div>
            </div>
          ))}
          <h3>{trial.report.title}</h3>
          <p>{trial.report.answer}</p>
          <p>
            The <a href="/?evaluation=landing">earlier browser test</a> returned
            HTTP 429 on all eight visits. Confirm access with the merchant
            before retrying.
          </p>
          <p className="sub">
            One merchant, two URLs. A repeated response may be cached. The team
            had seen this issue before and withheld those observations from the
            planner.
          </p>
        </>
      ) : tab === "Agent trace" ? (
        <>
          <p>{trial.question}</p>
          <AutonomousTrace
            data={trial.autonomy}
            tools={researchLabels}
            events={trial.events}
            report={trial.report}
          />
        </>
      ) : (
        <>
          <p>
            The agent had to start with the shared page. It could select the
            Decaf link, regular House control and a repeat from the outset. It
            chose the extra check after reading the first page.
          </p>
          {checks.map(([k, pass]) => (
            <div className="step" key={k}>
              <span>{pass ? "Pass" : "Miss"}</span>
              <b>{k}</b>
            </div>
          ))}
          <p>
            Plan changes count only when the model adds or reorders a check
            following an unexpected target and executes it. The app validated
            the cited evidence and supplied the wording. This single trial
            cannot establish reliability across campaigns.
          </p>
          <a href="/research-study.json" download>
            Download the saved observations and plan ↓
          </a>
        </>
      )}
    </section>
  );
}
