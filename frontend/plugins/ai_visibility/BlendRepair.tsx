import { useState } from "react";
import {
  resolveBlend,
  displayBlend,
  type Blend,
  type Policy,
} from "../../blend-policy.mjs";
import "./replication.css";
import "./diagnosis.css";
import "./blend-repair.css";

type Candidate = {
  key: string;
  label: string;
  policy: Policy;
  passed: Record<string, number>;
  total: Record<string, number>;
  example: null | {
    link: string;
    saved: string | null;
    mode: string;
    at: string;
    expected: string;
    seen: string;
  };
};
export type RepairData = {
  winner: string;
  variants: Blend[];
  modes: Record<string, string>;
  candidates: Candidate[];
  fits: string[];
  date: string;
  browser: string;
  restricted: boolean;
  next: string;
  rollback: string;
};
function sum(counts: Record<string, number>) {
  return Object.values(counts)
    .reduce((a, b) => a + b, 0)
    .toLocaleString("en-GB");
}
export default function BlendRepair({
  data: d,
  impact,
}: {
  data: RepairData;
  impact?: () => void;
}) {
  const chosen = d.candidates.find((c) => c.key === d.winner)!;
  const [incoming, setIncoming] = useState(
    d.variants.find((v) => v.name === "Dark Decaf")!.id,
  );
  const [saved, setSaved] = useState("House Decaf");
  const [mode, setMode] = useState("preference");
  const [against, setAgainst] = useState("baseline");
  const comparison = d.candidates.find((c) => c.key === against)!;
  const search = incoming ? "?variant=" + incoming : "";
  const resolve = (candidate: Candidate) =>
    resolveBlend(d.variants, search, saved || null, candidate.policy, mode).map(
      displayBlend,
    );
  const after = resolve(chosen)[2];
  const fromShared = resolveBlend(
    d.variants,
    "",
    saved || null,
    chosen.policy,
    mode,
  )[2];
  return (
    <section aria-label="Blend repair" className="rp dx br">
      <small>Local reproduction · Archived catalogue from {d.date}</small>
      <h2>Try a different link</h2>
      <p>
        The incoming link applies once. Change the saved blend to simulate a
        shopper preference. These controls stay inside this report.
      </p>
      <div className="rpOptions">
        <label>
          Incoming link
          <select
            value={incoming}
            onChange={(e) => setIncoming(e.target.value)}
          >
            <option value="">Shared ten-pack</option>
            {d.variants.map((v) => (
              <option key={v.id} value={v.id}>
                {v.name}
                {v.available ? "" : " · sold out"}
              </option>
            ))}
            <option value="999999">Unknown variant</option>
          </select>
        </label>
        <label>
          Saved blend
          <select value={saved} onChange={(e) => setSaved(e.target.value)}>
            <option value="">None · fresh profile</option>
            {d.variants.map((v) => (
              <option key={v.id} value={v.name}>
                {v.name}
              </option>
            ))}
            <option>Removed blend</option>
          </select>
        </label>
      </div>
      <div className="brPreview" aria-live="polite">
        <small>With the repair</small>
        <strong>{after.name}</strong>
        <small>
          {after.sku
            ? after.sku + " · " + after.id
            : "Missing or ambiguous selector"}
        </small>
        <div>
          {after.buy
            ? "Available in the fixture"
            : after.id
              ? "Sold out · purchase disabled"
              : "Purchase disabled"}
        </div>
        <div>
          On return to the shared page · <b>{fromShared?.name}</b>
        </div>
      </div>
      <div className="brActions">
        <button disabled={!incoming} onClick={() => setIncoming("")}>
          Open shared page
        </button>
        <button
          disabled={!after.id || after.name === saved}
          onClick={() => setSaved(after.name)}
        >
          Save this blend
        </button>
      </div>
      <div className="rpOptions">
        <label>
          Original behaviour
          <select value={mode} onChange={(e) => setMode(e.target.value)}>
            {Object.entries(d.modes).map(([id, name]) => (
              <option key={id} value={id}>
                {id === "aligned" ? "Already working" : name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Compare against
          <select value={against} onChange={(e) => setAgainst(e.target.value)}>
            {d.candidates
              .filter((c) => c.key !== d.winner)
              .map((c) => (
                <option key={c.key} value={c.key}>
                  {c.label}
                </option>
              ))}
          </select>
        </label>
      </div>
      {[comparison, chosen].map((c) => (
        <div key={c.key} className="dxRule">
          <b>{c.label}</b>
          <div className="dxStages">
            {resolve(c).map((s, i) => (
              <div key={i}>
                <small>{["First render", "Startup", "Settled"][i]}</small>
                {s.name}
              </div>
            ))}
          </div>
        </div>
      ))}
      {d.fits.length > 0 && (
        <p>
          Possible explanations if the saved study readings were final ·{" "}
          {d.fits.map((k) => d.modes[k]).join(" · ")}. The comparison also
          covers a working control.
        </p>
      )}
      <div className="rpMetric">
        <h2>Regression results</h2>
        <small>
          Chromium {d.browser} · Each scenario checks the three stages,
          returning to the shared page and deliberately changing the saved
          choice.
        </small>
        {d.candidates.map((c) => (
          <div className="brScore" key={c.key}>
            <div>
              <b>{c.label}</b>
              <span>
                {sum(c.passed)} / {sum(c.total)}
              </span>
            </div>
            {c.example ? (
              <small>
                {c.example.link} · {c.example.at} showed {c.example.seen}{" "}
                instead of {c.example.expected} with{" "}
                {c.example.saved
                  ? c.example.saved + " saved"
                  : "no saved choice"}
                .
              </small>
            ) : (
              <small>Passed every group · selected locally</small>
            )}
          </div>
        ))}
        <details>
          <summary>Checks by group</summary>
          {Object.entries(chosen.total).map(([group, n]) => (
            <div key={group} className="brScore">
              <div>
                {group}
                <span>
                  {chosen.passed[group]} / {n}
                </span>
              </div>
            </div>
          ))}
          <p>
            Each URL has 23 preference states and six original behaviours.
            Tracked links include extra URL parameters. Counts describe
            simulated cases, not shoppers.
          </p>
        </details>
      </div>
      <div className="rpMetric">
        <b>Before any merchant change</b>
        <p>{d.next}</p>
        <small>{d.rollback}</small>
        {impact && (
          <button className="brLaunch" onClick={impact}>
            Estimate commercial impact
          </button>
        )}
      </div>
    </section>
  );
}
