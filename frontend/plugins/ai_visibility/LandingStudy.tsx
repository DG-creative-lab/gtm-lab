import { useEffect, useState } from "react";

type Count = { correct: number; assigned: number; unknown: number };
type Arm = "grind" | "variant";
type Visit = {
  session: number;
  position: number;
  arm: Arm;
  url: string;
  started: string;
  retained: string | null;
  status: number | null;
  visible: string | null;
  issue: string | null;
  evidence: { buy: string } | null;
  samples: { label: string | null; button: string | null; ms: number }[];
};
export type LandingResult = {
  version: string;
  browser: string;
  title: string;
  next: string;
  rows: Visit[];
  totals: Record<"fresh" | "returning", Record<Arm, Count>>;
};
const names = { grind: "Shared link", variant: "Decaf link" };

export function LandingEvidence({ result: r }: { result: LandingResult }) {
  const [repeat, setRepeat] = useState(false);
  const counts = r.totals[repeat ? "returning" : "fresh"];
  const unknown = counts.grind.unknown + counts.variant.unknown;
  const limited = r.rows.filter((v) => v.status === 429).length;
  return (
    <>
      <div className="stress" role="status">
        <strong>{r.title}</strong>
        {limited > 0 && (
          <p>
            The store returned HTTP 429 on {limited} of 8 assigned visits. A
            blocked page tells us nothing about the blend selected.
          </p>
        )}
        <p>{r.next}</p>
      </div>
      <div className="filters" role="group" aria-label="Visit type">
        <button aria-pressed={!repeat} onClick={() => setRepeat(false)}>
          Fresh sessions
        </button>
        <button aria-pressed={repeat} onClick={() => setRepeat(true)}>
          Repeat visits
        </button>
      </div>
      <div aria-live="polite">
        <p>
          {repeat
            ? "Each link was assigned second in the same tab as the other link."
            : "Each link was assigned first in two empty browser sessions."}{" "}
          The target was House Decaf before any click.
        </p>
        <div className="ciTable">
          <table>
            <thead>
              <tr>
                <th>Link</th>
                <th>Decaf / assigned</th>
                <th>Unknown</th>
              </tr>
            </thead>
            <tbody>
              {(["grind", "variant"] as const).map((arm) => {
                const a = counts[arm];
                return (
                  <tr key={arm}>
                    <th scope="row">{names[arm]}</th>
                    <td>
                      {a.correct} / {a.assigned}
                    </td>
                    <td>{a.unknown}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {unknown > 0 && (
          <p className="sub">
            {unknown} of 4 selections could not be verified. Those visits remain
            in the denominator. {unknown === 4 && "No comparison is possible."}
          </p>
        )}
      </div>
      <details>
        <summary>Inspect all eight assignments in order</summary>
        <p className="sub">
          The shared link points to the taster pack. The Decaf link adds variant
          40922412449849.
        </p>
        {r.rows.map((v, i) => (
          <div className="retailRow" key={i}>
            <div>
              <strong>
                {v.session} · {v.position === 1 ? "Fresh" : "Repeat"} ·{" "}
                {names[v.arm]}
              </strong>
              <small>
                {v.started.slice(11, 19)} UTC ·{" "}
                {v.status ? "HTTP " + v.status : "No response"} ·{" "}
                {v.retained === v.url
                  ? "URL retained"
                  : v.retained
                    ? "URL changed"
                    : "URL unverified"}
              </small>
              <small>
                HTML buy target · {v.evidence?.buy ?? "Unavailable"}
              </small>
              {v.samples.map((s, j) => (
                <small key={j}>
                  {s.ms} ms · Label {s.label ?? "unclear"} · Button{" "}
                  {s.button ?? "unclear"}
                </small>
              ))}
            </div>
            <span>{v.issue ?? v.visible}</span>
          </div>
        ))}
      </details>
      <p className="sub">
        {r.rows[0].started.slice(0, 10)} · Chromium {r.browser} · {r.version}.
        One desktop with UK language and time settings. This checks blend
        selection only. It cannot establish ranking, checkout behaviour or
        sales.
      </p>
    </>
  );
}

export function LandingStudy({ simulate }: { simulate: () => void }) {
  const [result, set] = useState<LandingResult>(),
    [error, fail] = useState(false);
  useEffect(() => {
    fetch("/landing-study.json")
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then(set)
      .catch(() => fail(true));
  }, []);
  if (!result)
    return (
      <p role="status">
        {error
          ? "Couldn’t load the saved landing study."
          : "Loading the saved study…"}
      </p>
    );
  return (
    <section className="evaluation retailStudy competition">
      <div className="evalMeta">
        <span>GRIND / UK · CONTROLLED EXPERIMENT</span>
        <span>Saved study · 4 sessions</span>
      </div>
      <h1>Which blend opens first?</h1>
      <p>
        The test compared the shared ten-pack link with the House Decaf link.
        The plan required the displayed blend and the selected button to agree
        at three and five seconds.
      </p>
      <LandingEvidence result={result} />
      <button className="openStudy" onClick={simulate}>
        Compare the simulated storefront rules →
      </button>
      <h3>What changed after this run</h3>
      <p>
        Version 1 attempted all eight visits. Version 2 stops on the first
        access restriction and records the remaining assignments as unattempted.
      </p>
      <p className="sub">
        This public study stays separate from project evidence. Opening this
        view makes no merchant requests.
      </p>
    </section>
  );
}
