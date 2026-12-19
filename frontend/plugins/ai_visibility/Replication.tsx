import { useState } from "react";
import { ArrowRight, MessageSquareText } from "lucide-react";
import { post, type Workspace } from "../../workspace";
import "./replication.css";

type Rate = {
  n: number;
  hits: number;
  interval: number[] | null;
  agreement: number | null;
};
type Measure = {
  metric: "top3" | "picked" | "verified";
  baseline: Rate;
  variant: Rate;
  gains: number;
  losses: number;
  ties: number;
  delta: number | null;
  change_interval: number[] | null;
  by_order: number[];
  rounds: number[];
};
type Task = {
  slot: string;
  round: number;
  shopper: string;
  surface: string;
  reviewed: boolean;
};
export type ReplicationData = {
  baseline: string;
  variant: string;
  questions: string[];
  controls: string[];
  surfaces: string[];
  evidence: string;
  limits: string;
  sessions: string[];
  pilot_pairs?: number;
  reviewed: number;
  planned: number;
  rounds?: number;
  session?: string;
  advice?: string;
  common?: number[];
  platforms?: {
    surface: string;
    pairs: number;
    metrics: Measure[];
    controls: {
      reviewed: number;
      planned: number;
      incompatible: number;
      clarified: number;
      excluded: number;
    };
  }[];
  issues?: { round: number; surface: string; reasons: string[] }[];
  schedule?: Task[];
  next?: Task | null;
  frozen?: string;
  harms?: string[];
};

const names = {
  top3: "Top three",
  picked: "First pick",
  verified: "Verified offer",
};
function Estimate({ rate: r }: { rate: Rate }) {
  if (!r.n) return <span>Unknown</span>;
  return (
    <div>
      <strong>
        {r.hits}/{r.n} · {Math.round((100 * r.hits) / r.n)}%
      </strong>
      <small>
        {r.interval ? r.interval.join("–") + "%" : "Range withheld"}
      </small>
      {r.agreement !== null && <small>{r.agreement}% agreement</small>}
    </div>
  );
}

function Changes({ data: d }: { data: ReplicationData }) {
  const [metric, setMetric] = useState<Measure["metric"]>("top3");
  if (!d.platforms?.some((p) => p.pairs > 0)) return null;
  return (
    <div className="rpChart">
      <label>
        Paired change
        <select
          value={metric}
          onChange={(e) => setMetric(e.target.value as Measure["metric"])}
        >
          {Object.entries(names).map(([key, label]) => (
            <option value={key} key={key}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <p>
        {d.variant} minus {d.baseline}, in percentage points. A range crossing
        zero leaves the direction uncertain.
      </p>
      {d.platforms.map((p) => {
        const m = p.metrics.find((m) => m.metric === metric)!;
        const range = m.change_interval;
        return (
          <div className="rpSeries" key={p.surface}>
            <div>
              <strong>{p.surface}</strong>
              <span>
                {m.baseline.n} of {d.rounds} pairs
              </span>
            </div>
            <div aria-hidden="true" className="rpAxis">
              {range && (
                <i
                  style={{
                    left: (100 + range[0]) / 2 + "%",
                    width: (range[1] - range[0]) / 2 + "%",
                  }}
                />
              )}
              {m.delta !== null && (
                <b style={{ left: (100 + m.delta) / 2 + "%" }} />
              )}
            </div>
            <small>
              {m.delta === null
                ? "No usable pairs"
                : (m.delta > 0 ? "+" : "") +
                  m.delta +
                  " points · " +
                  (range
                    ? "95% range " + range.join(" to ")
                    : "Range withheld")}
            </small>
          </div>
        );
      })}
      <div className="rpKey">
        <span>−100</span>
        <span>0</span>
        <span>+100</span>
      </div>
      <small>
        Each dot shows one platform’s paired change. Lines show uncertainty
        within that platform. Compare only matching rounds.
      </small>
    </div>
  );
}

function Plan({
  d,
  workspace,
  created,
}: {
  d: ReplicationData;
  workspace: Workspace;
  created: (id: string) => Promise<void>;
}) {
  const [rounds, setRounds] = useState(4);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const total = rounds * d.surfaces.length * (2 + d.controls.length);
  return (
    <details className="rpPlan">
      <summary>Plan a replication</summary>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (saving) return;
          const f = new FormData(e.currentTarget);
          setError("");
          setSaving(true);
          try {
            const res = await post(
              "/api/projects/" + workspace.project.id + "/replication",
              {
                revision: workspace.revision,
                rounds,
                session: f.get("session"),
                approved: f.has("approved"),
              },
            );
            const result = await res.json();
            if (!res.ok)
              throw Error(
                typeof result.detail === "string"
                  ? result.detail
                  : "Check the study settings.",
              );
            await created(result.id);
          } catch (err) {
            setError(
              err instanceof Error ? err.message : "Could not create study.",
            );
          } finally {
            setSaving(false);
          }
        }}
      >
        <p>
          Each round alternates which question comes first. Use a fresh
          conversation for every question and keep market, model, memory and
          search settings consistent on each platform.
        </p>
        {d.questions.map((q, i) => (
          <div key={i} className="rpPrompt">
            <strong>{i ? d.variant : d.baseline}</strong>
            <p>{q}</p>
          </div>
        ))}
        <p>
          {d.surfaces.join(" · ")}
          <br />
          {d.controls.length
            ? "Controls · " + d.controls.join(" · ")
            : "No control questions planned."}
        </p>
        <div className="rpOptions">
          <label>
            Rounds per platform
            <select
              value={rounds}
              onChange={(e) => setRounds(Number(e.target.value))}
            >
              {[2, 4, 6, 8, 10, 12].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
          <label>
            Same access on all platforms
            <select required name="session" defaultValue="">
              <option value="" disabled>
                Choose sign-in state
              </option>
              <option value="signed in">Signed in</option>
              <option value="signed out">Signed out</option>
            </select>
          </label>
        </div>
        <p>
          <strong>{total} first answers</strong> in a new project. Only the
          campaign definition is copied. The pilot and its reviews stay here. No
          searches run automatically.
        </p>
        <label className="rpCheck">
          <input type="checkbox" required name="approved" />I checked that only
          the intended factor changes between the two questions.
        </label>
        {error && <p role="alert">{error}</p>}
        <button className="ldPrimary" disabled={saving}>
          {saving ? "Creating…" : "Create replication study"}{" "}
          <ArrowRight size={16} />
        </button>
      </form>
    </details>
  );
}

export function Replication({
  data: d,
  workspace,
  created,
  ask,
  collect,
}: {
  data: ReplicationData;
  workspace?: Workspace;
  created?: (id: string) => Promise<void>;
  ask?: () => void;
  collect?: (slot: string) => void;
}) {
  const active = !!d.rounds;
  return (
    <section className="rp" aria-label="Replication and confidence">
      <div className="ldKicker">
        {active
          ? d.reviewed + " / " + d.planned + " reviewed · " + d.session
          : "Repeatability"}{" "}
        · {d.evidence}
      </div>
      <h2>
        {active ? "Replication and confidence" : "Would the result repeat?"}
      </h2>
      {!active ? (
        <p>
          {d.pilot_pairs} complete paired{" "}
          {d.pilot_pairs === 1 ? "round" : "rounds"} across {d.surfaces.length}{" "}
          platforms.{" "}
          {d.sessions.length > 1 || d.sessions.includes("uncontrolled")
            ? "Session conditions vary or are unknown. "
            : ""}
          A separate study is needed to estimate repeatability.
        </p>
      ) : (
        <>
          <p>{d.advice}</p>
          {d.next && !d.harms?.length && collect && (
            <button className="ldPrimary" onClick={() => collect(d.next!.slot)}>
              Open {d.next.slot} · {d.next.shopper} <ArrowRight size={16} />
            </button>
          )}
          {d.schedule && (
            <details>
              <summary>
                Collection order · {d.rounds} rounds per platform
              </summary>
              <p>
                Frozen {new Date(d.frozen!).toLocaleString()}. Keep the same
                account state. Use a fresh conversation and record the actual
                time for every answer.
              </p>
              {d.schedule.map((t) => (
                <button
                  className="rpTask"
                  key={t.slot}
                  onClick={() => collect?.(t.slot)}
                >
                  <span>
                    {t.reviewed ? "✓ " : ""}
                    {t.slot}
                  </span>
                  <span>{t.surface}</span>
                  <span>{t.shopper}</span>
                </button>
              ))}
            </details>
          )}
          <p>
            {d.common?.length} of {d.rounds} rounds passed the protocol on every
            platform. Each platform below uses its own eligible pairs.
          </p>
          <Changes data={d} />
          {d.platforms?.map((p) => (
            <details key={p.surface}>
              <summary>
                {p.surface} · {p.pairs}/{d.rounds} eligible pairs
              </summary>
              {p.controls.planned > 0 && (
                <p>
                  All controls · {p.controls.reviewed}/{p.controls.planned}{" "}
                  reviewed · {p.controls.clarified} conditional ·{" "}
                  {p.controls.excluded} ruled out · {p.controls.incompatible}{" "}
                  wrong fit
                </p>
              )}
              {p.metrics.map((m) => (
                <div key={m.metric} className="rpMetric">
                  <strong>{names[m.metric]}</strong>
                  {m.delta === null ? (
                    <p>No usable pairs yet.</p>
                  ) : (
                    <>
                      <div className="rpRates">
                        <div>
                          <span>{d.baseline}</span>
                          <Estimate rate={m.baseline} />
                        </div>
                        <div>
                          <span>{d.variant}</span>
                          <Estimate rate={m.variant} />
                        </div>
                      </div>
                      <p>
                        Change {m.delta > 0 ? "+" : ""}
                        {m.delta} percentage points · {m.gains} gains ·{" "}
                        {m.losses} losses · {m.ties} ties
                      </p>
                      <small>
                        {m.change_interval && (
                          <>
                            Paired 95% range · {m.change_interval.join(" to ")}{" "}
                            percentage points
                            {m.change_interval[0] <= 0 &&
                            m.change_interval[1] >= 0
                              ? " · Direction uncertain"
                              : ""}
                            <br />
                          </>
                        )}
                        Rounds {m.rounds.join(", ")} · Net gains with baseline
                        first {m.by_order[0]}, variant first {m.by_order[1]}
                      </small>
                    </>
                  )}
                </div>
              ))}
            </details>
          ))}
          {!!d.issues?.length && (
            <details>
              <summary>Pending or excluded rounds · {d.issues.length}</summary>
              {d.issues.map((i) => (
                <p key={i.surface + i.round}>
                  {i.surface} · Round {i.round} · {i.reasons.join(" · ")}
                </p>
              ))}
            </details>
          )}
          <small>{d.limits}</small>
        </>
      )}
      {workspace && created && (
        <Plan d={d} workspace={workspace} created={created} />
      )}
      {ask && (
        <button className="ldText" onClick={ask}>
          <MessageSquareText size={16} /> Ask about confidence
        </button>
      )}
    </section>
  );
}
