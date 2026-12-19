import { useState } from "react";
import { MessageSquareText } from "lucide-react";
import { post } from "../../workspace";
import "./replication.css";
import "./variant-probe.css";

type Reading = {
  arm: string;
  expected: string | null;
  visible: string | null;
  verdict: string;
  url: string;
};
export type ProbeData = {
  state: string;
  basis: string;
  advice: string;
  limits: string;
  targets: {
    arm: string;
    expected: string;
    sku: string;
    url: string;
    slots: string[];
    picks: number;
  }[];
  arms: string[];
  control: string;
  deferred: { title: string; reason: string; slots: string[] }[];
  result: null | {
    browser?: string;
    basis: string;
    rows: (Reading & {
      status: number | null;
      started: string;
      issue: string;
      samples: { ms: number; label: string | null; button: string | null }[];
    })[];
  };
  observation?: null | { rows: (Reading & { at: string })[]; summary: string };
};
const states: Record<string, string> = {
  ready: "Ready for review",
  hold: "On hold",
  restricted: "Access restricted · Inconclusive",
  interrupted: "Interrupted",
  running: "Run reserved",
  matched: "Expected blends observed",
  inconclusive: "Inconclusive",
  mismatch: "Wrong blend observed",
};
export function VariantProbe({
  data: d,
  project,
  refresh,
  ask,
  diagnose,
  repair,
  impact,
  citations,
  busy,
}: {
  data: ProbeData;
  project?: string;
  refresh?: () => Promise<void>;
  ask?: () => void;
  diagnose?: () => void;
  repair?: () => void;
  impact?: () => void;
  citations?: () => void;
  busy?: boolean;
}) {
  const [running, setRunning] = useState(false),
    [error, setError] = useState("");
  async function run() {
    if (!project || !refresh || running || busy) return;
    setError("");
    setRunning(true);
    try {
      const response = await post(
        "/api/projects/" + project + "/variant-probe",
        { approved: true, basis: d.basis },
      );
      if (!response.ok) {
        const message = await response.json();
        throw Error(
          typeof message.detail === "string"
            ? message.detail
            : "Review this plan before starting.",
        );
      }
      await refresh();
    } catch (e) {
      setError(
        e instanceof Error
          ? e.message
          : "Check the saved result before retrying.",
      );
    } finally {
      setRunning(false);
    }
  }
  return (
    <section className="rp vp" aria-label="Experiment selection">
      <small>Experiment selection · {states[d.state]}</small>
      <h2>Do Grind’s links select the right blend?</h2>
      <p>{d.advice}</p>
      {d.observation && (
        <div className="vpObserved">
          <strong>In-app browser · same profile</strong>
          <p>{d.observation.summary}</p>
          {d.observation.rows.map((r) => (
            <div className="vpRow" key={r.arm}>
              <a href={r.url} target="_blank" rel="noreferrer">
                {r.expected || "Shared page"} ↗
              </a>
              <span>{r.visible || "Unknown"}</span>
              <span>{r.verdict}</span>
            </div>
          ))}
          <small>
            Recorded separately on {d.observation.rows[0].at.slice(0, 10)}.
            Timing and browser history were uncontrolled.
          </small>
        </div>
      )}
      {d.result && d.result.rows.length > 0 && (
        <>
          <h3>Fresh sessions · Chromium {d.result.browser}</h3>
          {d.result.basis !== d.basis && (
            <p>
              Previous revision. These results do not apply to the new plan.
            </p>
          )}
          {d.result.rows.map((r) => (
            <div className="vpRow" key={r.arm}>
              <strong>{r.expected || "Shared page"}</strong>
              <span>{r.status ? "HTTP " + r.status : "—"}</span>
              <span>{r.issue || r.visible + " · " + r.verdict}</span>
            </div>
          ))}
          <details>
            <summary>Check the readings</summary>
            {d.result.rows.map((r) => (
              <p key={r.arm}>
                {r.expected || "Shared page"} · {r.started} ·{" "}
                {r.samples.length
                  ? r.samples
                      .map(
                        (s) =>
                          s.ms +
                          " ms · label " +
                          (s.label || "?") +
                          " · button " +
                          (s.button || "?"),
                      )
                      .join(" / ")
                  : "No selection recorded"}
              </p>
            ))}
          </details>
        </>
      )}
      {d.targets.length > 0 && (
        <details open={d.state === "ready"}>
          <summary>
            Selection and evidence · {d.arms.length} planned visits
          </summary>
          <p>
            Test one link per supported blend, ordered by distinct answers and
            then first picks. Exclude disputed cards. Use the shared URL once as
            the control.
          </p>
          {d.targets.map((t) => (
            <p key={t.arm}>
              <a href={t.url} target="_blank" rel="noreferrer">
                {t.expected} ↗
              </a>{" "}
              · {t.sku} · {t.slots.length} answers · {t.picks} first picks
              <small>{t.slots.join(" · ")}</small>
            </p>
          ))}
          <a target="_blank" rel="noreferrer" href={d.control}>
            Shared ten-pack ↗
          </a>
          {d.deferred.map((t) => (
            <p key={t.title}>
              <b>{t.title}</b> · {t.reason}
            </p>
          ))}
        </details>
      )}
      <small>{d.limits}</small>
      {project && refresh && d.state === "ready" && (
        <>
          <p>
            Read up to {d.arms.length} public Grind pages. Compare the label and
            highlighted option at 3 and 5 seconds. Stop on restricted access. No
            basket actions.
          </p>
          <button
            disabled={running || busy}
            className="ldPrimary"
            onClick={run}
          >
            {running
              ? "Checking the storefront…"
              : "Approve and run landing check"}
          </button>
        </>
      )}
      {error && <p role="alert">{error}</p>}
      {diagnose && (d.result || d.observation) && (
        <button
          className="ldText"
          disabled={running || busy}
          onClick={diagnose}
        >
          <MessageSquareText size={16} /> Diagnose the storefront locally
        </button>
      )}
      {repair && (d.result || d.observation) && (
        <button className="ldText" disabled={running || busy} onClick={repair}>
          <MessageSquareText size={16} /> Test a local repair
        </button>
      )}
      {impact && d.targets.length > 0 && (
        <button className="ldText" disabled={running || busy} onClick={impact}>
          <MessageSquareText size={16} /> Estimate commercial impact
        </button>
      )}
      {citations && (
        <button
          className="ldText"
          disabled={running || busy}
          onClick={citations}
        >
          <MessageSquareText size={16} /> Compare Torrié and optimise citations
        </button>
      )}
      {ask && (
        <button className="ldText" disabled={running || busy} onClick={ask}>
          <MessageSquareText size={16} /> Ask about the experiment
        </button>
      )}
    </section>
  );
}
