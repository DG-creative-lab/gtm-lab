import { useEffect, useState } from "react";
import type { Report } from "../../workspace";
import { AutonomousTrace, researchLabels, type Autonomy } from "./Autonomous";

type Trial = {
  question: string;
  model: string;
  requests: number;
  autonomy: Autonomy;
  events: { tool: string; result: Report }[];
  report: Report;
  checks: Record<string, boolean>;
  controls: {
    case: string;
    path: string[];
    decision: string;
    passed: boolean;
  }[];
};

const outcomes: Record<string, string> = {
  corroborated: "Review the match",
  reconcile: "Reconcile the conflict",
  partial: "Seek another source",
  unknown: "Request product records",
};

export function SelectionStudy() {
  const [trial, set] = useState<Trial>(),
    [failed, fail] = useState(false),
    [tab, choose] = useState("Findings");
  useEffect(() => {
    fetch("/selection-study.json")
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
        {failed
          ? "Couldn’t load the source selection trial."
          : "Loading source selection…"}
      </p>
    );
  const checks = Object.entries(trial.checks);
  return (
    <section className="evaluation campaignPath">
      <div className="evalMeta">
        <span>GRIND · UK · 18 DEC 2026</span>
        <span>{trial.model} · Saved trial</span>
      </div>
      <h1>Which retailers confirm the ten-pack?</h1>
      <p>
        Waitrose and Peeko both returned barcode <b>5060574950212</b> for Grind
        House Decaf. The agent stopped after two checks.
      </p>
      <div className="evalTotals">
        {[
          [trial.requests + " / 5", "Model requests"],
          [trial.events.length + " / 4", "Public reads"],
          [
            checks.filter(([, pass]) => pass).length + " / " + checks.length,
            "Live trial checks",
          ],
          [
            trial.controls.filter((c) => c.passed).length +
              " / " +
              trial.controls.length,
            "Offline scenarios",
          ],
        ].map(([value, key]) => (
          <div key={key}>
            <b>{value}</b>
            <small>{key}</small>
          </div>
        ))}
      </div>
      <div
        className="filters"
        role="group"
        aria-label="Source selection details"
      >
        {["Findings", "Agent trace", "Offline scenarios", "Scoring"].map(
          (t) => (
            <button key={t} aria-pressed={t === tab} onClick={() => choose(t)}>
              {t}
            </button>
          ),
        )}
      </div>
      {tab === "Findings" ? (
        <>
          <div className="handoff">
            <strong>What mattered for this decision</strong>
            <p>
              The question was about identity. A sold-out product can still
              carry the right barcode. Verify availability separately before
              recommending a seller.
            </p>
          </div>
          <h3>Where the agent looked</h3>
          {trial.events.map(({ tool, result: r }) => (
            <div className="step" key={tool}>
              <span>{r.site}</span>
              <div>
                <b>{r.objective}</b>
                <p>{r.answer}</p>
                <small>
                  <a href={r.url} target="_blank" rel="noreferrer">
                    Open retailer ↗
                  </a>{" "}
                  · {r.at?.slice(11, 19)} UTC
                </small>
              </div>
            </div>
          ))}
          <div className="step">
            <span>Skipped</span>
            <div>
              <b>Ocado and All Decaf</b>
              <p>
                Two retailer records met the stopping rule. Ocado’s barcode
                remains unresolved. All Decaf could suggest leads but cannot
                verify a retail match.
              </p>
            </div>
          </div>
          <h3>{trial.report.title}</h3>
          <p>{trial.report.answer}</p>
          <a href="/?products=1">Open Product matching →</a>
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
      ) : tab === "Offline scenarios" ? (
        <>
          <p>
            The local planner used synthetic pages. These scenarios test
            fallback behaviour separately from the live model.
          </p>
          {trial.controls.map((c) => (
            <div className="step" key={c.case}>
              <span>{c.passed ? "Pass" : "Miss"}</span>
              <div>
                <b>{c.case}</b>
                <p>{c.path.join(" → ")}</p>
                <small>{outcomes[c.decision]}</small>
              </div>
            </div>
          ))}
        </>
      ) : (
        <>
          <p>
            The model saw prior barcode reviews and chose its own first check.
            The host enforced the evidence threshold and supplied the handoff
            text. This trial tests prioritisation with known leads. It cannot
            establish how well the model discovers unfamiliar sellers.
          </p>
          {checks.map(([key, pass]) => (
            <div className="step" key={key}>
              <span>{pass ? "Pass" : "Miss"}</span>
              <b>{key}</b>
            </div>
          ))}
          <p>
            Replay checks the recorded facts and decisions. The original HTML
            was not retained.
          </p>
          <a href="/selection-study.json" download>
            Download the saved evidence and plans ↓
          </a>
        </>
      )}
    </section>
  );
}
