import { useState, useEffect, useRef } from "react";
import { ArrowUpRight, Download, RefreshCw } from "lucide-react";
import { post } from "../../workspace";

const arms = ["original", "composting"] as const;
type Arm = (typeof arms)[number];
const names = { original: "Original", composting: "Home composting" };
type Reading = {
  prompt: string;
  prompt_digest: string;
  proposed: string;
  suggestion: string | null;
  task: string;
  reviewed: string | null;
  reason: string;
  unknown: string;
  alternative: string;
  action: string;
  signals: { key: string; label: string; quote: string }[];
};
type Result = {
  query: string;
  position: number | null;
  sku: string | null;
  price: string | null;
  stock: string | null;
  at: string;
  kept: string[];
  omitted: string[];
  checks: string[];
  ids: string[];
  more: boolean | null;
  original_claim: boolean;
  compost_claim: boolean;
};
type Pair = Record<Arm, Result> & {
  key: string;
  name: string;
  note: string;
  change: number | null;
};
export type Intent = {
  pairs: Pair[];
  origin: string | null;
  version: string;
  summary: string;
  evidence: string | null;
  limits: string;
  count: number;
  labels: Record<string, string>;
  readings: Record<Arm, Reading>;
};

function save(data: Intent) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  a.download =
    "grind-intent-" +
    data.pairs[0].original.at.slice(0, 19).replaceAll(":", "-") +
    ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}

function Rank({ row }: { row: Result }) {
  return (
    <span className="intentRank">
      {row.position ? "#" + row.position : "Off page"}
      {row.position && !row.sku && <small>No decaf variant</small>}
    </span>
  );
}

export function ShopperIntent({
  data,
  project,
  readOnly = false,
  revision,
  refresh,
  ask,
}: {
  data: Intent;
  project?: string;
  readOnly?: boolean;
  revision?: string;
  refresh?: () => Promise<void>;
  ask?: () => void;
}) {
  const canEdit = !!project && !readOnly;
  const [arm, setArm] = useState<Arm>("composting");
  const [index, select] = useState(1);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const live = useRef(true);
  useEffect(() => {
    live.current = true;
    return () => {
      live.current = false;
    };
  }, []);
  const pair = data.pairs[index];
  const reading = data.readings[arm];
  const row = pair?.[arm];
  const first = data.pairs[0]?.original;
  const suggested = data.pairs.findIndex(
    (item) => item.key === reading.suggestion,
  );
  async function submit(task?: string) {
    const action = task ? "review_intent" : "intent";
    setBusy(action);
    setError("");
    try {
      const response = await post("/api/projects/" + project + "/merchant", {
        action,
        revision,
        ...(task
          ? { review: { arm, task, prompt_digest: reading.prompt_digest } }
          : {}),
      });
      if (!response.ok) {
        const detail = (await response.json()).detail;
        throw Error(
          typeof detail === "string"
            ? detail
            : "Unable to update the experiment.",
        );
      }
      if (live.current) await refresh?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Check the connection.");
    } finally {
      setBusy("");
    }
  }
  return (
    <div className="competition merchant xp intent" aria-busy={!!busy}>
      {project && (
        <div className="ciHead">
          <div>
            <small>Grind · UK · Query transformation</small>
            <h1>Shopper intent</h1>
          </div>
          {first && (
            <button
              title="Export JSON"
              aria-label="Export intent evidence"
              onClick={() => save(data)}
            >
              <Download />
            </button>
          )}
        </div>
      )}
      <div className="mrControls">
        {first && (
          <small>
            {data.origin} · {first.at.slice(0, 19).replace("T", " ")} UTC
          </small>
        )}
        {readOnly && <small>Read only</small>}
        {canEdit && (
          <button disabled={!!busy} onClick={() => submit()}>
            <RefreshCw />
            {busy === "intent"
              ? "Running searches…"
              : "Repeat " + data.count + " searches"}
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="mrAlert">
          {error}
        </p>
      )}
      <div className="ciReason">
        {first && <strong>What changes when the question gets shorter?</strong>}
        <p>{data.summary}</p>
        {data.evidence && <small>{data.evidence}</small>}
      </div>
      {first && (
        <>
          <h3>10 Pod Box position on Grind UCP</h3>
          <small>
            Choose a row to inspect the wording and the details it leaves out.
          </small>
          <div className="intentGrid">
            <div>
              <span>Search</span>
              <span>Original</span>
              <span>Composting</span>
              <span>Change</span>
            </div>
            {data.pairs.map((item, i) => (
              <button
                key={item.key}
                aria-pressed={index === i}
                onClick={() => select(i)}
              >
                <span>{item.name}</span>
                <Rank row={item.original} />
                <Rank row={item.composting} />
                <span>
                  {item.change === null
                    ? "—"
                    : item.change === 0
                      ? "Same"
                      : (item.change < 0 ? "↑ " : "↓ ") + Math.abs(item.change)}
                </span>
              </button>
            ))}
          </div>
        </>
      )}
      <div className="ciTest">
        <nav className="rcTabs" aria-label="Shopper question">
          {arms.map((k) => (
            <button
              key={k}
              disabled={!!busy}
              aria-pressed={arm === k}
              onClick={() => setArm(k)}
            >
              {names[k]}
            </button>
          ))}
        </nav>
        {row && (
          <div aria-live="polite">
            <h3>
              {pair.name} · <Rank row={row} />
            </h3>
            <p className="intentQuery">{row.query}</p>
            <small>{pair.note}</small>
            <dl>
              <div>
                <dt>Retained</dt>
                <dd>
                  {row.kept.join(" · ")}
                  <small>
                    Every request sets the country to GB.
                    {arm === "composting" &&
                      pair.key !== "full" &&
                      " The keywords lose the distinction between a preference and a requirement."}
                  </small>
                </dd>
              </div>
              <div>
                <dt>Left out</dt>
                <dd>
                  {row.omitted.join(" · ") || "Original wording preserved"}
                </dd>
              </div>
              <div>
                <dt>House Decaf</dt>
                <dd>
                  {row.sku
                    ? [
                        row.sku,
                        row.price ? "£" + row.price : "Price unknown",
                        row.stock?.replaceAll("_", " "),
                      ].join(" · ")
                    : "Not observed"}
                  {row.sku && (
                    <small>
                      Merchant description mentions{" "}
                      {[
                        row.original_claim && "Nespresso Original",
                        row.compost_claim && "home composting",
                      ]
                        .filter(Boolean)
                        .join(" and ") || "neither tracked claim"}
                      .
                    </small>
                  )}
                </dd>
              </div>
              <div>
                <dt>Still to check</dt>
                <dd>
                  {row.checks.join(" · ") ||
                    "Verify the landing page and final offer."}
                </dd>
              </div>
            </dl>
            <small>
              {row.at.slice(0, 19).replace("T", " ")} UTC · {row.ids.length}{" "}
              products ·{" "}
              {row.more === null
                ? "Next page unknown"
                : row.more
                  ? "More pages"
                  : "No more pages"}
            </small>
          </div>
        )}
      </div>
      <h3>What did the shopper ask for?</h3>
      <p>{reading.prompt}</p>
      <details>
        <summary>Trace the stated details</summary>
        {reading.signals.map((s) => (
          <p key={s.key}>
            <strong>{s.label}</strong> · “{s.quote}”
          </p>
        ))}
      </details>
      <div className="ciTest">
        <small>Proposed task · {data.labels[reading.proposed]}</small>
        <p>
          “{reading.reason}” {reading.alternative}
        </p>
        <small>{reading.unknown}</small>
        {canEdit && (
          <>
            <h3>Review this interpretation</h3>
            <small>
              Choose a task to save it for the {names[arm].toLowerCase()}{" "}
              question in this project. This leaves the searches unchanged.
            </small>
            <div className="mrControls">
              {Object.entries(data.labels).map(([k, label]) => (
                <button
                  key={k}
                  aria-pressed={!!reading.reviewed && reading.task === k}
                  disabled={!!busy}
                  onClick={() => submit(k)}
                >
                  {label}
                </button>
              ))}
            </div>
          </>
        )}
        <div aria-live="polite">
          <strong>
            {reading.reviewed
              ? "Reviewed · " +
                data.labels[reading.task] +
                " · " +
                reading.reviewed.slice(0, 10)
              : "Suggested next step"}
          </strong>
          <p>{reading.action}</p>
          {suggested >= 0 && (
            <small>
              Candidate starting query · {data.pairs[suggested][arm].query}
            </small>
          )}
        </div>
      </div>
      <details>
        <summary>How the experiment works</summary>
        <p>
          We run the full questions and five shorter pairs using the same GB
          profile and UCP version {data.version}. We alternate which condition
          goes first. Each short pair adds only “home compostable” to the
          original search.
        </p>
        <p>
          Use the category and synonym rows to isolate pods versus capsules.
          Compare the synonym and final rows to isolate removing decaf.
        </p>
        <p>
          The{" "}
          <a
            href="https://ai-knowledge-hub.org/library/geometry-of-intention-llms-human-goals-marketing/"
            target="_blank"
            rel="noreferrer"
          >
            research on interpreting intent ↗
          </a>{" "}
          informed how we separate the shopper’s words from the proposed task.
        </p>
        {canEdit && (
          <p>
            {first && "Export before repeating to keep the current run. "}
            Only the fixed queries go to Grind. A complete run replaces the last
            set of searches in this project.
          </p>
        )}
      </details>
      <p className="sub">{data.limits}</p>
      {ask && (
        <button className="primary" disabled={!!busy} onClick={ask}>
          Discuss shopper intent <ArrowUpRight />
        </button>
      )}
    </div>
  );
}
