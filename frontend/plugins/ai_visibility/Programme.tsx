import { useEffect, useState } from "react";
import type { Report } from "../../workspace";
import { AutonomousTrace, researchLabels, type Autonomy } from "./Autonomous";

export type ProgrammeData = {
  items: {
    key: string;
    label: string;
    question: string;
    status: string;
    finding: string;
    action: string;
    checks: string[];
    requires: string[];
  }[];
  checked: number;
  pages: number;
  limit: number;
  parent: string;
  hold: boolean;
};

export function RunOptions({
  agenda,
  prepare,
}: {
  agenda: NonNullable<Report["agenda"]>;
  prepare: (pages: number) => void;
}) {
  const [pages, setPages] = useState(0);
  const ready = agenda.filter((item) => !item.requires.length);
  const retail = ready.some((item) => item.route === "selection");
  const links = ready.some((item) => item.route === "research");
  const limits =
    retail && links ? [1, 2, 3, 4] : retail ? [1, 2] : links ? [2] : [];
  return (
    <section className="campaignPath" aria-label="Combined research settings">
      <div className="handoff">
        <strong>Investigate together</strong>
        <p>
          Share four checks across {ready.length} ready{" "}
          {ready.length === 1 ? "question" : "questions"}. Each saved check or
          public page attempt counts, even if a site blocks access.
        </p>
        <div className="skillLine">
          <select
            aria-label="Public page limit"
            value={pages}
            onChange={(e) => setPages(Number(e.target.value))}
          >
            <option value={0}>Saved evidence only</option>
            {limits.map((n) => (
              <option value={n} key={n}>
                Up to {n} public {n === 1 ? "page" : "pages"}
              </option>
            ))}
          </select>
          <button className="main" onClick={() => prepare(pages)}>
            Prepare combined run
          </button>
        </div>
      </div>
    </section>
  );
}

function label(id: string) {
  return researchLabels[id] || id;
}

export function ProgrammeReport({
  data,
  stale = false,
  refresh,
}: {
  data: ProgrammeData;
  stale?: boolean;
  refresh?: () => void;
}) {
  return (
    <section className="campaignPath" aria-label="Combined research report">
      <div className="evalMeta">
        <span>
          {data.checked} of {data.items.length} priorities investigated
        </span>
        <span>
          {data.limit
            ? data.pages +
              " of " +
              data.limit +
              (data.limit === 1
                ? " public page attempted"
                : " public pages attempted")
            : "Saved evidence only"}
        </span>
      </div>
      {stale && (
        <div className="handoff" role="status">
          <p>
            The source agenda or project evidence changed. These findings are
            historical; refresh priorities before continuing.
          </p>
          {refresh && <button onClick={refresh}>Refresh priorities</button>}
        </div>
      )}
      {data.hold && (
        <p role="status">
          Conflicting evidence paused further public checks. Review the records
          before proceeding.
        </p>
      )}
      {data.items.map((item) => (
        <div key={item.key} className="step">
          <span className={item.status === "Hold" ? "miss" : ""}>
            {item.status}
          </span>
          <div>
            <small>{item.label}</small>
            <p>
              <b>{item.question}</b>
            </p>
            <p>{item.finding}</p>
            {item.requires.length ? (
              <p>
                <strong>Waiting for</strong> ·{" "}
                {item.requires
                  .map((k) => data.items.find((x) => x.key === k)?.label || k)
                  .join(", ")}
              </p>
            ) : !stale ? (
              <p>
                <strong>Next step</strong> · {item.action}
              </p>
            ) : null}
            {item.checks.length > 0 && (
              <small>Evidence · {item.checks.map(label).join(" · ")}</small>
            )}
          </div>
        </div>
      ))}
    </section>
  );
}

type Trial = {
  requests: number;
  model: string;
  checks: Record<string, boolean>;
  report: Report & { programme: ProgrammeData };
  autonomy: Autonomy;
  events: { tool: string; result: Report }[];
};

export function ProgrammeStudy() {
  const [trial, set] = useState<Trial>(),
    [error, fail] = useState(false),
    [tab, choose] = useState("Report");
  useEffect(() => {
    fetch("/programme-study.json")
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then(set)
      .catch(() => fail(true));
  }, []);
  if (!trial)
    return (
      <p role="status">
        {error
          ? "Couldn’t load the combined research trial."
          : "Loading the combined research trial…"}
      </p>
    );
  const checks = Object.entries(trial.checks);
  return (
    <section className="evaluation campaignPath">
      <div className="evalMeta">
        <span>GRIND UK · HOUSE DECAF TEN-PACK</span>
        <span>{trial.model} · 18 Dec 2026</span>
      </div>
      <h1>What changed after Ocado blocked access?</h1>
      <p>
        The agent dropped the Waitrose comparison and checked two Grind links.
        The shared page pointed to regular House in the HTML. That moved the
        feed check ahead of the shopper baseline.
      </p>
      <div className="evalTotals">
        {[
          [trial.requests, "Model requests"],
          [trial.events.length, "Checks used"],
          [
            trial.autonomy.plans.filter((p) => p.changed).length,
            "Plan revisions",
          ],
          [
            checks.filter(([, ok]) => ok).length + " / " + checks.length,
            "Trial criteria met",
          ],
        ].map(([v, k]) => (
          <div key={k}>
            <b>{v}</b>
            <small>{k}</small>
          </div>
        ))}
      </div>
      <div
        className="filters"
        role="group"
        aria-label="Combined research trial details"
      >
        {["Report", "Agent trace", "Scoring"].map((t) => (
          <button key={t} aria-pressed={t === tab} onClick={() => choose(t)}>
            {t}
          </button>
        ))}
      </div>
      {tab === "Report" ? (
        <ProgrammeReport data={trial.report.programme} />
      ) : tab === "Agent trace" ? (
        <AutonomousTrace
          data={trial.autonomy}
          events={trial.events}
          tools={researchLabels}
          report={trial.report}
        />
      ) : (
        <>
          <p>
            The model chose the order and revised its plan. The host enforced
            limits, retired retailer checks after the block, flagged the feed
            question and wrote the report from recorded evidence.
          </p>
          {checks.map(([name, ok]) => (
            <div className="step" key={name}>
              <span>{ok ? "Pass" : "Miss"}</span>
              <b>{name}</b>
            </div>
          ))}
          <p>
            This single trial tests coordination. It leaves the shopper’s
            browser selection, the merchant export and any visibility effect
            unverified.
          </p>
          <a href="/programme-study.json" download>
            Download trial summary ↓
          </a>
        </>
      )}
    </section>
  );
}
