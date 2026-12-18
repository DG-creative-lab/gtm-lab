import { useEffect, useState } from "react";
import type { Report, Route } from "../../workspace";
import { AutonomousTrace, researchLabels, type Autonomy } from "./Autonomous";

export type Checkpoint = {
  id: string;
  at: string;
  message: string;
  carried?: number;
  ready: { label: string; reason: string }[];
  waiting?: string[];
  retired?: string[];
  snapshot?: string;
  question?: string;
  discardable?: boolean;
  recovery?: {
    operation: string;
    parent: string;
    snapshot: string;
    question: { text: string; case: string; view: string };
    route: Route;
  };
};

export function ResearchCheckpoint({
  data,
  prepare,
  recover,
  discard,
}: {
  data: Checkpoint;
  prepare?: (pages: number, snapshot?: string) => void;
  recover?: () => void;
  discard?: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  return (
    <section className="campaignPath" aria-label="Research checkpoint">
      <div className="handoff">
        <div className="evalMeta">
          <span>RESEARCH CHECKPOINT</span>
          <span>Saved {data.at.slice(0, 16)} UTC</span>
        </div>
        <p>{data.message}</p>
        {data.ready.map((item) => (
          <p key={item.label}>
            <b>{item.label}</b> · {item.reason}
          </p>
        ))}
        {!!data.waiting?.length && (
          <p>Waiting on prerequisites · {data.waiting.join(", ")}</p>
        )}
        {!!data.retired?.length && (
          <p>
            No longer flagged in the current evidence ·{" "}
            {data.retired.join(", ")}
          </p>
        )}
        {data.recovery && recover && (
          <button disabled={busy} onClick={recover}>
            Restore retry draft
          </button>
        )}
        {data.discardable && discard && (
          <button
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              setError(false);
              try {
                await discard();
              } catch {
                setError(true);
              } finally {
                setBusy(false);
              }
            }}
          >
            Discard interrupted resume
          </button>
        )}
        {error && (
          <p role="alert">
            Couldn’t discard this continuation. Refresh and try again.
          </p>
        )}
        {data.ready.length > 0 && data.snapshot && prepare && (
          <>
            <button className="main" onClick={() => prepare(0, data.snapshot)}>
              Resume research
            </button>
            <div>
              <small>Prepares a draft · No public page requests</small>
            </div>
          </>
        )}
      </div>
    </section>
  );
}

export type ProgrammeData = {
  retained?: number;
  retired?: string[];
  items: {
    key: string;
    label: string;
    question: string;
    status: string;
    finding: string;
    action: string;
    checks: string[];
    requires: string[];
    source?: string;
    saved_at?: string;
    reason?: string;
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
  const rows =
    data.retained === undefined
      ? data.items
      : [
          ...data.items.filter((item) => !item.source),
          ...data.items.filter((item) => item.source),
        ];
  return (
    <section className="campaignPath" aria-label="Combined research report">
      <div className="evalMeta">
        <span>
          {data.retained === undefined
            ? data.checked +
              " of " +
              data.items.length +
              " priorities investigated"
            : data.checked +
              " checked this turn · " +
              data.retained +
              " carried forward"}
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
      {!!data.retired?.length && (
        <p>No longer flagged · {data.retired.join(", ")}</p>
      )}
      {data.hold && (
        <p role="status">
          Conflicting evidence paused further public checks. Review the records
          before proceeding.
        </p>
      )}
      {rows.map((item) => (
        <div key={item.key} className="step">
          <span className={item.status === "Hold" ? "miss" : ""}>
            {item.status}
          </span>
          <div>
            <small>
              {item.label}
              {item.source
                ? " · Earlier finding"
                : item.reason
                  ? " · " + item.reason
                  : ""}
            </small>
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
              <small>
                Evidence · {item.checks.map(label).join(" · ")}
                {item.source && (
                  <>
                    <br />
                    {item.source === "programme" ? (
                      <a href="?evaluation=programme">
                        Original investigation ↗
                      </a>
                    ) : (
                      <button
                        onClick={() =>
                          document
                            .getElementById("turn-" + item.source)
                            ?.scrollIntoView({ block: "start" })
                        }
                      >
                        Open earlier report · {item.saved_at?.slice(0, 16)} UTC
                        ↑
                      </button>
                    )}
                  </>
                )}
              </small>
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

export function ProgrammeStudy({ resume = false }: { resume?: boolean }) {
  const file = resume ? "/resume-study.json" : "/programme-study.json";
  const [trial, set] = useState<Trial>(),
    [error, fail] = useState(false),
    [tab, choose] = useState("Report");
  useEffect(() => {
    fetch(file)
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then(set)
      .catch(() => fail(true));
  }, [file]);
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
      {resume ? (
        <>
          <h1>What needed checking after a restart?</h1>
          <p>
            We reopened the saved Grind investigation with a{" "}
            <b>synthetic merchant export</b>. Its shared link omitted the Decaf
            variant. The agent checked the new feed evidence and the deferred
            shopper baseline. It made no website visits.
          </p>
        </>
      ) : (
        <>
          <h1>What changed after Ocado blocked access?</h1>
          <p>
            The agent dropped the Waitrose comparison and checked two Grind
            links. The shared page pointed to regular House in the HTML. That
            moved the feed check ahead of the shopper baseline.
          </p>
        </>
      )}
      <div className="evalTotals">
        {[
          [trial.requests, "Model requests"],
          [trial.events.length, "Checks used"],
          [
            resume
              ? trial.report.programme.retained
              : trial.autonomy.plans.filter((p) => p.changed).length,
            resume ? "Earlier findings" : "Plan revisions",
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
            {resume ? (
              "The workspace used per-question evidence changes to select eligible checks. The model chose their order and cited both. Reopening the database again left no new checks."
            ) : (
              <>
                The model chose the order and revised its plan. The host
                enforced limits, retired retailer checks after the block,
                flagged the feed question and wrote the report from recorded
                evidence.
              </>
            )}
          </p>
          {checks.map(([name, ok]) => (
            <div className="step" key={name}>
              <span>{ok ? "Pass" : "Miss"}</span>
              <b>{name}</b>
            </div>
          ))}
          <p>
            {resume ? (
              "The feed row is fictional. This run tests continuation within a known brief. No actual Grind feed or shopper recommendation was verified."
            ) : (
              <>
                This single trial tests coordination. It leaves the shopper’s
                browser selection, the merchant export and any visibility effect
                unverified.
              </>
            )}
          </p>
          <a href={file} download>
            Download trial summary ↓
          </a>
        </>
      )}
    </section>
  );
}
