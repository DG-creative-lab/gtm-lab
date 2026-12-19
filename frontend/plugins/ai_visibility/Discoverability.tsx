import { useState, useEffect, useRef } from "react";
import { ArrowUpRight, Download, RefreshCw } from "lucide-react";
import { post } from "../../workspace";

const arms = ["original", "composting"] as const;
type Arm = (typeof arms)[number];
const titles = { original: "Original", composting: "Home composting" };
type Trial = {
  ids: string[];
  at: string;
  more: boolean | null;
  sku: string | null;
  position: number | null;
  status: string;
  variants: number | null;
  price: string | null;
  stock: string | null;
};
type Pair = Record<Arm, Trial> & {
  change: number | null;
  overlap: number;
  passed: string[];
};
type Answer = {
  task: string;
  slot?: string;
  grind: string;
  torrie: string;
  date: string;
};
export type Experiment = {
  origin: string;
  version: string;
  agent: string;
  profile: string;
  target: string;
  identical: boolean;
  pairs: Pair[];
  queries: Record<Arm, string>;
  labels: Record<string, string>;
  answers: Partial<Record<Arm, Answer>>;
  summary: string;
  evidence: string;
  limits: string;
};

function save(data: Experiment) {
  const a = document.createElement("a");
  a.download =
    "grind-discoverability-" + data.pairs[0].original.at.slice(0, 10) + ".json";
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}

function Positions({ data, pair }: { data: Experiment; pair: Pair }) {
  const [focus, setFocus] = useState(data.target);
  const left = pair.original.ids,
    right = pair.composting.ids;
  const n = Math.max(left.length, right.length);
  const lines = left
    .filter((id) => right.includes(id))
    .sort((a, b) => Number(a === focus) - Number(b === focus));
  const rank = (ids: string[], id: string) =>
    ids.includes(id) ? "#" + (ids.indexOf(id) + 1) : "Off page";
  if (!n) return <p>Both first pages were empty.</p>;
  return (
    <>
      <div className="xpPlot">
        {arms.map((k, i) => (
          <div className={i ? "xpRight" : "xpLeft"} key={k}>
            <strong>{titles[k]}</strong>
            {pair[k].ids.map((id, idx) => (
              <button
                type="button"
                key={id}
                title={data.labels[id]}
                aria-pressed={id === focus}
                aria-label={
                  titles[k] + " position " + (idx + 1) + " · " + data.labels[id]
                }
                onClick={() => setFocus(id)}
              >
                <span>{data.labels[id]}</span>
                <b>{idx + 1}</b>
              </button>
            ))}
          </div>
        ))}
        <svg
          viewBox={"0 0 100 " + n * 32}
          preserveAspectRatio="none"
          style={{ height: n * 32 }}
          aria-hidden="true"
        >
          {lines.map((id) => (
            <line
              key={id}
              x1="0"
              x2="100"
              y1={left.indexOf(id) * 32 + 16}
              y2={right.indexOf(id) * 32 + 16}
              stroke={id === focus ? "var(--accent)" : "var(--edge)"}
              strokeWidth={id === focus ? 3 : 1.5}
              vectorEffect="non-scaling-stroke"
            />
          ))}
        </svg>
      </div>
      <div className="xpReadout" aria-live="polite">
        <strong>{data.labels[focus] ?? "10 Pod Box"}</strong>
        <span>
          {rank(left, focus)} → {rank(right, focus)}
        </span>
      </div>
      <small>
        Select a product on either side to trace it. {pair.overlap} products
        appeared on both first pages.{" "}
        {pair.passed.length > 0 &&
          "Moved ahead of the 10 Pod Box · " +
            pair.passed.map((i) => data.labels[i]).join(", ") +
            "."}
      </small>
    </>
  );
}
export function Discoverability({
  data,
  showRecord,
  project,
  readOnly = false,
  revision,
  refresh,
  ask,
}: {
  data: Experiment;
  showRecord: (slot: string) => void;
  project?: string;
  readOnly?: boolean;
  revision?: string;
  refresh?: () => Promise<void>;
  ask?: () => void;
}) {
  const canCheck = !!project && !readOnly;
  const [pairIndex, setPair] = useState(0),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const live = useRef(true);
  useEffect(() => {
    live.current = true;
    return () => {
      live.current = false;
    };
  }, []);
  const pair = data.pairs[pairIndex];
  async function rerun() {
    setBusy(true);
    setError("");
    try {
      const r = await post("/api/projects/" + project + "/merchant", {
        action: "experiment",
        revision,
      });
      if (!r.ok) {
        const detail = (await r.json()).detail;
        throw Error(
          typeof detail === "string" ? detail : "Unable to repeat searches.",
        );
      }
      if (live.current) await refresh?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Check the connection.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="competition merchant xp" aria-busy={busy}>
      {project && (
        <div className="ciHead">
          <div>
            <small>Grind · UK · Paired search experiment</small>
            <h1>Catalogue discoverability</h1>
          </div>
          <button
            aria-label="Export experiment evidence"
            title="Export JSON"
            onClick={() => save(data)}
          >
            <Download />
          </button>
        </div>
      )}
      <div className="mrControls">
        <small>
          {data.origin} ·{" "}
          {data.pairs[0].original.at.slice(0, 19).replace("T", " ")} UTC
          {readOnly && " · Read only"}
        </small>
        {canCheck && (
          <button disabled={busy} onClick={rerun}>
            <RefreshCw />
            {busy ? "Checking both pairs…" : "Repeat 4 searches"}
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="mrAlert">
          {error}
        </p>
      )}
      <div className="ciReason">
        <strong>
          Does a preference for home composting change the results?
        </strong>
        <p>{data.summary}</p>
        <small>{data.evidence}</small>
      </div>
      <details>
        <summary>Compare the two shopper questions</summary>
        {arms.map((k) => (
          <div key={k}>
            <small>{titles[k]}</small>
            <p>
              {k === "composting"
                ? data.queries[k]
                    .split(/(I prefer pods I can compost at home\.)/)
                    .map((s, i) => (i === 1 ? <mark key={i}>{s}</mark> : s))
                : data.queries[k]}
            </p>
          </div>
        ))}
      </details>
      <h3>Grind search vs ChatGPT Search</h3>
      <div className="ciTable">
        <table>
          <thead>
            <tr>
              <th>Observation</th>
              <th>Original</th>
              <th>Home composting</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th>
                10 Pod Box<small>Grind UCP</small>
              </th>
              {arms.map((k) => (
                <td key={k}>
                  {data.pairs.map((p, i) => (
                    <div key={i}>
                      Pair {i + 1} ·{" "}
                      {p[k].position ? "#" + p[k].position : "Off page"}
                    </div>
                  ))}
                </td>
              ))}
            </tr>
            <tr>
              <th>
                House Decaf<small>Variant returned</small>
              </th>
              {arms.map((k) => (
                <td key={k}>
                  {data.pairs.filter((p) => p[k].sku).length} of 2 searches
                </td>
              ))}
            </tr>
            <tr>
              <th>
                Grind<small>ChatGPT Search</small>
              </th>
              {arms.map((k) => {
                const a = data.answers[k];
                return (
                  <td key={k}>
                    {a ? (
                      <>
                        <button
                          onClick={() =>
                            showRecord(a.slot ?? "field:" + a.task)
                          }
                        >
                          {a.grind} <ArrowUpRight />
                        </button>
                        <small>{a.date}</small>
                      </>
                    ) : (
                      "No matched answer"
                    )}
                  </td>
                );
              })}
            </tr>
          </tbody>
        </table>
      </div>
      <p className="sub">
        Grind orders products in its own store. ChatGPT chooses among brands.
        Each linked answer used the exact question above.
      </p>
      <h3>First-page product order</h3>
      <nav className="rcTabs" aria-label="Search pair">
        {["Pair 1 · A → B", "Pair 2 · B → A"].map((label, i) => (
          <button
            key={i}
            aria-pressed={i === pairIndex}
            onClick={() => setPair(i)}
          >
            {label}
          </button>
        ))}
      </nav>
      <Positions key={pair.original.at} data={data} pair={pair} />
      <details>
        <summary>Check the method and timestamps</summary>
        <p>
          Only the composting sentence changes. Both requests use{" "}
          <a href={data.profile} target="_blank" rel="noreferrer">
            Grind UCP ↗
          </a>{" "}
          {data.version}, the same{" "}
          <a href={data.agent} target="_blank" rel="noreferrer">
            test profile ↗
          </a>
          , GB and the default first page. A is the original question. B adds
          the preference.
        </p>
        {data.pairs.map((p, i) => (
          <div key={i}>
            <strong>Pair {i + 1}</strong>
            {(i ? [...arms].reverse() : arms).map((k) => (
              <p key={k}>
                {titles[k]} · {p[k].at.slice(11, 23)} UTC · {p[k].ids.length}{" "}
                products
                {p[k].more === null
                  ? " · next page unknown"
                  : p[k].more
                    ? " · more pages"
                    : ""}
                <small>
                  {p[k].sku || p[k].status} {p[k].price && " · £" + p[k].price}{" "}
                  {p[k].stock?.replaceAll("_", " ")}
                </small>
              </p>
            ))}
          </div>
        ))}
        <p>
          {data.identical
            ? "Each question returned identical response hashes across the two runs."
            : "At least one response hash changed between runs."}
        </p>
        {canCheck && (
          <small>
            Repeating replaces the project’s previous experiment after all four
            searches succeed. Export this run first to keep a copy. ChatGPT
            answers are never sent to Grind.
          </small>
        )}
      </details>
      <p className="sub">{data.limits}</p>
      {ask && (
        <button className="primary" disabled={busy} onClick={ask}>
          Discuss this experiment <ArrowUpRight />
        </button>
      )}
    </div>
  );
}
