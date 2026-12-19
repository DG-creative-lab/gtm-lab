import { useState } from "react";
import "./replication.css";
import "./diagnosis.css";
import "./blend-repair.css";

const arms: Record<string, string> = {
  house: "House Decaf",
  dark: "Dark Decaf",
  shared: "Shared page",
};
type Initial = {
  buy: string;
  blend: string;
  button: string;
  label: string;
  input: string;
  sku: string;
  theme: string;
  digest: string;
};
type Trace = { arm: string; saved: string | null; states: string[] };
export type DiagnosisData = {
  archive: { date: string; pages: Record<string, Initial> };
  profile: Record<string, string>;
  fresh: Record<string, string>;
  restricted: boolean;
  mechanisms: {
    rule: string;
    label: string;
    explanation: string;
    fits: (string | null)[];
    rows: Trace[];
  }[];
  check: { arm: string; saved: string | null };
  next: string;
  browser: string;
};
function observations(result: Record<string, string>) {
  return (
    Object.entries(result)
      .map(([key, value]) => arms[key] + " → " + value)
      .join(" · ") || "No usable readings"
  );
}
export function Diagnosis({
  data: d,
  repair,
}: {
  data: DiagnosisData;
  repair?: () => void;
}) {
  const [arm, setArm] = useState(d.check.arm),
    [saved, setSaved] = useState(d.check.saved || "");
  const compared =
    Object.keys(d.profile).length + Object.keys(d.fresh).length > 0;
  const count = d.mechanisms.reduce((sum, m) => sum + m.rows.length, 0);
  return (
    <section className="rp dx" aria-label="Storefront diagnosis">
      <small>Archived HTML · {d.archive.date}</small>
      <h2>Where did the blend change?</h2>
      <div className="rpRates">
        {["shared", "house"].map((k) => {
          const p = d.archive.pages[k];
          return (
            <div key={k}>
              <small>{arms[k]} · buy link</small>
              <strong>{p.buy}</strong>Selected blend · {p.button}
              <br />
              Tasting note · {p.label}
              <br />
              Theme · {p.blend} ({p.sku})<small>Form variant · {p.input}</small>
            </div>
          );
        })}
      </div>
      <p>
        Dark Decaf has no archived page. Its initial controls are modelled on
        House Decaf.
      </p>
      {(compared || d.restricted) && (
        <div className="rpMetric">
          <b>Saved project evidence</b>
          <p>
            Same profile · {observations(d.profile)}
            <br />
            Fresh sessions · {observations(d.fresh)}
          </p>
          {d.restricted && (
            <small>Access restricted. Public visits paused.</small>
          )}
        </div>
      )}
      <div className="rpMetric">
        <small>
          Local simulation · {count} visits · Chromium {d.browser}
        </small>
        <h2>Which rule could explain it?</h2>
        <p>
          Change one input at a time. The selected button, tasting note and form
          agree at each simulated stage. The starting example uses three
          distinct blends so you can tell which one wins.
        </p>
        <div className="rpOptions">
          <label>
            Incoming link
            <select value={arm} onChange={(e) => setArm(e.target.value)}>
              {Object.entries(arms).map(([key, label]) => (
                <option value={key} key={key}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Saved blend
            <select value={saved} onChange={(e) => setSaved(e.target.value)}>
              <option value="">None · fresh profile</option>
              <option>House</option>
              <option>House Decaf</option>
            </select>
          </label>
        </div>
        {(arm !== d.check.arm || saved !== (d.check.saved || "")) && (
          <button
            className="ldText"
            onClick={() => {
              setArm(d.check.arm);
              setSaved(d.check.saved || "");
            }}
          >
            Restore suggested check
          </button>
        )}
        <div aria-live="polite">
          {d.mechanisms.map((m) => {
            const row = m.rows.find(
              (r) => r.arm === arm && (r.saved || "") === saved,
            );
            if (!row) return null;
            return (
              <div className="dxRule" key={m.rule}>
                <b>{m.label}</b>
                {m.rule === "aligned" ? (
                  <small>Proposed change · simulation only</small>
                ) : null}
                <div className="dxStages">
                  {row.states.map((s, i) => (
                    <div key={i}>
                      <small>{["Initial HTML", "Startup", "Settled"][i]}</small>
                      {s}
                    </div>
                  ))}
                </div>
                <small>{m.explanation}</small>
              </div>
            );
          })}
        </div>
      </div>
      {compared && (
        <div className="rpMetric">
          <b>Which rules fit the saved readings?</b>
          <p>
            Assume the pages had settled and the same profile kept one saved
            choice across all links. Early observations could also miss a later
            correction.
          </p>
          {d.mechanisms
            .filter((m) => m.rule !== "aligned")
            .map((m) => (
              <div key={m.rule}>
                {m.label} ·{" "}
                {m.fits.length
                  ? Object.keys(d.profile).length
                    ? "Fits with " +
                      m.fits
                        .map((v) => (v ? v + " saved" : "no saved blend"))
                        .join(" or ")
                    : "Fits fresh readings"
                  : "Doesn’t fit"}
              </div>
            ))}
        </div>
      )}
      <div className="rpMetric">
        <b>Next check for the merchant</b>
        <p>{d.next}</p>
        <small>
          These simulated stages use local rules. No merchant scripts ran.
          Checkout and the live cause remain unverified.
        </small>
      </div>
      {repair && (
        <button className="brLaunch" onClick={repair}>
          Test a local repair
        </button>
      )}
    </section>
  );
}
