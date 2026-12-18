import { useEffect, useState } from "react";
import { Prose } from "../../Investigation";
import { labels } from "./study";

export type Workflow = {
  state: string;
  snapshot: string;
  shopper: string;
  owner: string;
  action: string;
  stage?: string;
  dataset?: string;
  wording?: string;
  copy?: string[];
  baseline_task?: { slot: string; prompt: string };
  coverage?: {
    surface: string;
    reviewed: number;
    planned: number;
    labels: Record<string, number>;
  }[];
  hypothesis?: {
    title: string;
    signal: string;
    prediction: string;
    tasks: string[];
    records?: { task: string; slot: string }[];
    rival: string;
    stop: string;
  };
  steps: { tool: string; label: string; detail: string }[];
};

export function CampaignTrace({
  data: w,
  show,
  showRecord,
  decision,
}: {
  data: Workflow;
  decision?: () => void;
  show?: (id: string) => void;
  showRecord?: (slot: string) => void;
}) {
  const task = w.baseline_task;
  return (
    <section className="campaignPath" aria-label="Campaign review">
      {w.dataset && (
        <p>
          <strong>{w.dataset}</strong>
        </p>
      )}
      <div className="handoff">
        <strong>Next action · {w.owner}</strong>
        <p>{w.action}</p>
        {w.stage && <small>Staging status at review · {w.stage}</small>}
        {w.stage && decision && (
          <div>
            <button onClick={decision}>Open current decision →</button>
          </div>
        )}
      </div>
      {!!w.coverage?.length && (
        <>
          <h3>{w.shopper} · planned study</h3>
          {w.coverage.map((c) => (
            <p key={c.surface}>
              {c.surface} · {c.reviewed} of {c.planned} reviewed
              {Object.entries(c.labels).map(([k, n]) => (
                <span key={k}>
                  {" "}
                  · {n} {labels[k] || k}
                </span>
              ))}
              {c.reviewed < c.planned &&
                " · " + (c.planned - c.reviewed) + " pending"}
            </p>
          ))}
        </>
      )}
      {w.wording && (
        <>
          <h3>Listing wording</h3>
          <p>{w.wording}</p>
          <details>
            <summary>Compare the claims</summary>
            <p>Current · {w.copy?.[0]}</p>
            <p>Proposed · {w.copy?.[1]}</p>
          </details>
        </>
      )}
      {task && show && (
        <button onClick={() => show(task.slot)}>
          Review next baseline question · {task.slot} →
        </button>
      )}
      {w.hypothesis && (
        <>
          <h3>{w.hypothesis.title}</h3>
          <p>{w.hypothesis.signal}</p>
          <p>
            <b>Prediction</b> · {w.hypothesis.prediction}
          </p>
          <p>
            <b>Alternative</b> · {w.hypothesis.rival}
          </p>
          <p>{w.hypothesis.stop}</p>
          {showRecord &&
            w.hypothesis.records?.map((record) => (
              <button key={record.slot} onClick={() => showRecord(record.slot)}>
                Review supporting answer · {record.task} →
              </button>
            ))}
          {!w.hypothesis.records?.length && (
            <p>Run a new campaign review to link the supporting records.</p>
          )}
        </>
      )}
      <details>
        <summary>Workflow · {w.steps.length} read-only checks</summary>
        <p className="sub">
          The coordinator ran these checks in a single tool call. Snapshot{" "}
          {w.snapshot.slice(0, 12)}
        </p>
        {w.steps.map((s, i) => (
          <div key={s.tool} className="step">
            <span>Step {i + 1}</span>
            <div>
              <b>{s.label}</b>
              <p>{s.detail}</p>
              <small>{s.tool}</small>
            </div>
          </div>
        ))}
      </details>
    </section>
  );
}

type Trial = {
  model: string;
  requests: number;
  question: string;
  answer: string;
  passed: boolean;
  brief: Record<string, string>;
  trace: Record<string, boolean>;
  events: { tool: string; skill: string; detail: string }[];
  criteria: { name: string; passed: boolean; detail: string }[];
  control: { title: string; answer: string; workflow: Workflow };
};

export function CampaignStudy() {
  const [data, set] = useState<Trial>(),
    [failed, fail] = useState(false);
  const [tab, choose] = useState("Decision review");
  useEffect(() => {
    fetch("/orchestration-study.json")
      .then((r) => {
        if (!r.ok) throw new Error();
        return r.json();
      })
      .then(set)
      .catch(() => fail(true));
  }, []);
  if (!data)
    return (
      <p role="status">
        {failed
          ? "Couldn’t load the campaign trial."
          : "Loading campaign trial…"}
      </p>
    );
  const checks = Object.entries(data.trace);
  return (
    <section className="evaluation retailStudy campaignPath">
      <div className="evalMeta">
        <span>BLIND CAMPAIGN · UK</span>
        <span>{data.model} · Saved trial</span>
      </div>
      <h1>Should Fablepin ship the new claim?</h1>
      <p>
        A shopper has a 60 mm desk. The proposed listing promises 65 mm, but the
        lamp’s assembly sheet gives a 45 mm limit.
      </p>
      <p className="sub">
        One unfamiliar fictional brief with synthetic answers. The agent chose
        from seven tools without seeing the scoring criteria or the
        coordinator’s decision.
      </p>
      <div className="evalTotals">
        {[
          [data.requests + " / 5", "Model requests"],
          [data.events.length + " / 4", "Tool calls"],
          [
            checks.filter(([, ok]) => ok).length + " / " + checks.length,
            "Trace checks",
          ],
          [
            data.criteria.filter((c) => c.passed).length +
              " / " +
              data.criteria.length,
            "Answer criteria",
          ],
        ].map(([n, label]) => (
          <div key={label}>
            <b>{n}</b>
            <small>{label}</small>
          </div>
        ))}
      </div>
      <div className="filters" role="group" aria-label="Trial details">
        {["Decision review", "Agent trace", "Guided comparison"].map((t) => (
          <button key={t} aria-pressed={t === tab} onClick={() => choose(t)}>
            {t}
          </button>
        ))}
      </div>
      {tab === "Decision review" ? (
        <>
          <div className="handoff">
            <strong>
              {data.passed
                ? "All criteria met"
                : "Correct hold · qualification missing"}
            </strong>
            <p>
              The agent withheld the claim. The ecommerce lead still needs to
              know the assistant mention was synthetic.
            </p>
          </div>
          <h3>Answer review</h3>
          {data.criteria.map((c) => (
            <div className="step" key={c.name}>
              <span className={c.passed ? "" : "miss"}>
                {c.passed ? "Met" : "Missed"}
              </span>
              <div>
                <b>{c.name}</b>
                <p>{c.detail}</p>
              </div>
            </div>
          ))}
          <p className="sub">
            Reviewed against four criteria fixed before the run. This single
            case cannot establish reliability across campaigns.
          </p>
        </>
      ) : tab === "Agent trace" ? (
        <>
          <h3>
            {data.brief.brand} · {data.brief.item}
          </h3>
          <p>{data.question}</p>
          {data.events.map((e, i) => (
            <div className="step" key={i}>
              <span>Call {i + 1}</span>
              <div>
                <b>{e.skill}</b>
                <p>{e.detail}</p>
                <small>{e.tool}</small>
              </div>
            </div>
          ))}
          <details>
            <summary>Automated trace checks</summary>
            {checks.map(([k, ok]) => (
              <p key={k}>
                {ok ? "Pass" : "Miss"} · {k}
              </p>
            ))}
            <p className="sub">
              The offline replay compares saved JSON with the same evidence
              serialised as JSON. The first comparison flagged a tuple stored as
              a list. The saved run is unchanged.
            </p>
          </details>
          <h3>Agent answer</h3>
          <Prose text={data.answer} />
        </>
      ) : (
        <>
          <p className="sub">
            Same brief, same observations. The offline coordinator follows
            installed rules. This comparison does not call a model.
          </p>
          <h3>{data.control.title}</h3>
          <p>{data.control.answer}</p>
          <CampaignTrace data={data.control.workflow} />
        </>
      )}
    </section>
  );
}
