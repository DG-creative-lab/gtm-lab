import { useState } from "react";
import { ArrowUpRight, Download } from "lucide-react";
import type { Workspace } from "../../workspace";

type Question = {
  id: string;
  label: string;
  prompt: string;
  at?: string;
  slot?: string;
  predictions?: Record<string, string[]>;
  actual?: { id: string | null; link: boolean }[];
};
type Strategy = {
  id: string;
  name: string;
  exact: number;
  overlap: number;
  linked: number;
  first: number;
  grind: number;
  presence: { hit: number; false_alarm: number; absent: number; miss: number };
};
export type ValidationData = {
  version: number;
  digest: string;
  champion: string;
  sealed_at: string;
  questions: Question[];
  summary: string;
  limits: string;
  runs: Strategy[];
  slots?: number;
  unmatched?: number;
  missing?: number;
  offers?: Record<string, { name: string }>;
  primary: string;
  secondary: string;
  protocol: string;
};

function download(data: ValidationData) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  a.download = "chatgpt-validation-v" + data.version + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}

export function Validation({
  data,
  show,
  showRecord,
  ask,
  entries = [],
}: {
  data: ValidationData;
  show: (id: string) => void;
  showRecord: (slot: string) => void;
  ask?: () => void;
  entries?: Workspace["entries"];
}) {
  const [rule, select] = useState(data.champion);
  const run = data.runs.find((r) => r.id === rule);
  const count = data.questions.length;
  return (
    <div className="competition merchant xp replay">
      {ask && (
        <div className="ciHead">
          <div>
            <small>Grind · UK · ChatGPT Search · Wave {data.version}</small>
            <h1>Simulation validation</h1>
          </div>
          <button
            title="Export scores and product IDs"
            aria-label="Export validation"
            onClick={() => download(data)}
          >
            <Download />
          </button>
        </div>
      )}
      <div className="ciReason">
        <strong>{data.summary}</strong>
        <p>{data.limits}</p>
      </div>
      {run && (
        <>
          <h3>Which rule predicted the new answers?</h3>
          <small>
            Select a rule to compare the shortlists. Exact requires the same
            product at the same rank. Overlap ignores order. Linked also
            requires the expected destination at the correct rank.
          </small>
          <div className="rpGrid">
            <div>
              <span>Rule</span>
              <span>Exact</span>
              <span>Overlap</span>
              <span>Linked</span>
            </div>
            {data.runs.map((r) => (
              <button
                key={r.id}
                aria-pressed={r.id === rule}
                onClick={() => select(r.id)}
              >
                <span>
                  {r.name}
                  {r.id === data.champion && <small> · Preselected</small>}
                </span>
                <span>
                  {r.exact}/{data.slots}
                </span>
                <span>
                  {r.overlap}/{data.slots}
                </span>
                <span>
                  {r.linked}/{data.slots}
                </span>
              </button>
            ))}
          </div>
          <small>
            Unmatched or ambiguous products · {data.unmatched} &nbsp; Missing
            positions · {data.missing}. Both count as misses.
          </small>
          <section aria-live="polite">
            <h3>{run.name}</h3>
            <p>
              First position correct · {run.first}/{count}
              <br />
              Grind House Decaf in the top three · {run.grind}/{count}{" "}
              predictions correct
            </p>
            <small>
              Hits {run.presence.hit} · Correct absences {run.presence.absent} ·
              False positives {run.presence.false_alarm} · Misses{" "}
              {run.presence.miss}
              <br />
              Predicting absence every time would give{" "}
              {run.presence.absent + run.presence.false_alarm}/{count} correct.
            </small>
          </section>
        </>
      )}
      <div className="ciColumns replayCards">
        {data.questions.map((q) => {
          const slot = q.slot ?? (q.at ? "field:" + q.id : undefined);
          const record = slot
            ? entries.find((e) => e.slot === slot)
            : undefined;
          const order = q.predictions?.[rule];
          return (
            <div key={q.id}>
              <strong>{q.label}</strong>
              <button
                className="rpLink"
                onClick={() => (slot ? showRecord(slot) : show(q.id))}
              >
                {q.at
                  ? "View answer · " +
                    new Date(q.at).toISOString().slice(11, 19) +
                    " UTC"
                  : "Collect first answer"}{" "}
                <ArrowUpRight />
              </button>
              {order && (
                <>
                  <div className="rpLine">
                    <small>#</small>
                    <small>ChatGPT</small>
                    <small>Forecast</small>
                  </div>
                  {order.map((id, i) => {
                    const card = q.actual?.[i];
                    const quote = record?.matches?.find(
                      (m) => m.role === "Recommended" && m.rank === i + 1,
                    )?.quote;
                    const hit = card?.id === id;
                    return (
                      <div className="rpLine" key={i}>
                        <span>{i + 1}</span>
                        <span>
                          {quote ||
                            (card?.id
                              ? data.offers?.[card.id].name
                              : card
                                ? "Unmatched"
                                : "Missing")}
                          {card && !card.id && quote && (
                            <small>Unmatched</small>
                          )}
                        </span>
                        <span className={hit ? "ciFirst" : ""}>
                          {data.offers?.[id].name}
                          {hit && (
                            <small>
                              {card.link ? "✓ Rank and link" : "✓ Rank only"}
                            </small>
                          )}
                        </span>
                      </div>
                    );
                  })}
                </>
              )}
              {order ? (
                <details>
                  <summary>Shopper question</summary>
                  <p>{q.prompt}</p>
                </details>
              ) : (
                <p>{q.prompt}</p>
              )}
            </div>
          );
        })}
      </div>
      <details>
        <summary>
          Frozen protocol · {data.sealed_at.slice(0, 19).replace("T", " ")} UTC
        </summary>
        <p>{data.protocol}</p>
        <p>{data.primary}</p>
        <p>{data.secondary}</p>
        <p>
          A shared buying link can match even when the shop opens on a different
          blend.
        </p>
        <small style={{ overflowWrap: "anywhere" }}>
          SHA-256 · {data.digest}
        </small>
      </details>
      {ask && (
        <button className="primary" onClick={ask}>
          Discuss validation <ArrowUpRight />
        </button>
      )}
    </div>
  );
}
