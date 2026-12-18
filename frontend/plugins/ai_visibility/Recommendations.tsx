import { useState } from "react";
import { MessageSquareText } from "lucide-react";
import "./recommendations.css";

type Product = {
  name: string;
  byline: string;
  displayed: string;
  rank: number | null;
  pick: boolean;
  identity: string;
  current_match?: { state: string; reason: string };
  target: boolean;
  flags: string[];
  url: string;
};
type Observation = {
  slot: string;
  surface: string;
  review: string;
  rank: number | null;
  picked: boolean;
  observed: string;
  session: string;
  products: Product[];
  verified: boolean;
};
type Block = {
  case: string;
  shopper: string;
  repeat: number;
  prompt: string;
  fit: string;
  aligned: boolean;
  pending: string[];
  answers: Observation[];
};
type Metrics = {
  answers: number;
  top3: number;
  picks: number;
  verified: number;
  unresolved: number;
};
export type Comparison = {
  snapshot?: string;
  brand: string;
  planned: number;
  reviewed: number;
  matched: number;
  evidence: string;
  total: Metrics;
  platforms: (Metrics & { surface: string })[];
  blocks: Block[];
  omitted?: number;
  tests: {
    title: string;
    hypothesis: string;
    action: string;
    slots: string[];
  }[];
  limits: string;
};

function position(a: Observation) {
  if (a.rank) return "#" + a.rank;
  if (a.review === "absent") return "Absent";
  if (a.review === "clarified") return "Conditional";
  if (a.review === "excluded") return "Excluded";
  if (a.review === "mentioned") return "Mention";
  return "Unranked";
}
function Products({ row }: { row: Observation }) {
  const choice = row.products.find((p) => p.pick);
  const cardBrand = choice?.byline.split(" · ")[0];
  const showBrand =
    cardBrand &&
    !choice?.name.toLowerCase().includes(cardBrand.toLowerCase()) &&
    !choice?.flags.length;
  const warnings = row.products.flatMap((p) => p.flags);
  return (
    <details className="recRow">
      <summary>
        <span>
          {row.surface}
          {warnings.length > 0 && <small>Check evidence</small>}
        </span>
        <span>
          {showBrand && cardBrand + " · "}
          {choice?.name || "No single pick"}
        </span>
        <strong className={row.rank ? "recRank" : ""}>
          {position(row)}
          {row.picked && <small>First pick</small>}
        </strong>
        <span>
          {row.verified
            ? "Verified"
            : row.review === "incompatible"
              ? "Wrong fit"
              : row.rank
                ? "Unverified"
                : "—"}
        </span>
      </summary>
      <div className="recDetail">
        <small>
          {row.slot} · {row.observed.slice(0, 10)} · {row.session}
          {row.review === "clarified" ? " · Asked or gave conditions" : ""}
        </small>
        {!row.products.length && <p>No classified recommendations saved.</p>}
        {row.products.map((p, i) => (
          <div className="recProduct" key={i}>
            <span>{p.rank ? "#" + p.rank : "–"}</span>
            <div>
              <b>{p.name}</b>
              {p.pick && " · First pick"}
              <small>
                {[
                  p.byline,
                  p.displayed,
                  p.identity && `At capture: ${p.identity}`,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </small>
              {p.url && (
                <a href={p.url} target="_blank" rel="noreferrer">
                  {new URL(p.url).hostname} ↗
                </a>
              )}
              {p.current_match && (
                <p>
                  Catalogue match when compared: {p.current_match.state}.{" "}
                  {p.current_match.reason}
                </p>
              )}
              {p.flags.map((flag) => (
                <p className="recFlag" key={flag}>
                  {flag}
                </p>
              ))}
            </div>
          </div>
        ))}
      </div>
    </details>
  );
}
export function Recommendations({
  data: d,
  ask,
  busy,
  historical = false,
  unconfirmed = false,
}: {
  data: Comparison;
  ask?: () => void;
  busy?: boolean;
  historical?: boolean;
  unconfirmed?: boolean;
}) {
  const [filter, setFilter] = useState("All");
  const shown = d.blocks.filter(
    (b) =>
      filter === "All" ||
      (filter === "Suitable" ? b.fit === "Fits" : b.fit !== "Fits"),
  );
  const total = d.total;
  return (
    <section className="rec" aria-label="Cross-platform recommendations">
      <div className="recHead">
        <div>
          <div className="ldKicker">
            {unconfirmed
              ? "Unconfirmed comparison · "
              : historical
                ? "Historical comparison · "
                : ""}
            {d.evidence} · {d.reviewed}/{d.planned} reviewed
          </div>
          <h2>{d.brand} across platforms</h2>
        </div>
        {ask && (
          <button className="ldPrimary" disabled={busy} onClick={ask}>
            <MessageSquareText size={16} />
            Compare in chat
          </button>
        )}
      </div>
      {total.answers > 0 ? (
        <>
          <div className="recMetrics">
            {(
              [
                ["Top three", total.top3],
                ["First pick", total.picks],
                ["Verified offer", total.verified],
              ] as const
            ).map(([label, n]) => (
              <div key={label}>
                <span>{label}</span>
                <b>
                  {n}
                  <small> / {total.answers}</small>
                </b>
              </div>
            ))}
          </div>
          <p>
            Counts use complete sets for suitable shoppers.
            {total.unresolved > 0 &&
              " Unresolved positions: " + total.unresolved + "."}
          </p>
        </>
      ) : (
        <p>No complete matched set for suitable shoppers yet.</p>
      )}
      <div className="recFilters" role="group" aria-label="Filter questions">
        {["All", "Suitable", "Controls"].map((f) => (
          <button
            key={f}
            aria-pressed={f === filter}
            onClick={() => setFilter(f)}
          >
            {f}
          </button>
        ))}
      </div>
      {!shown.length && <p>No questions in this group.</p>}
      {shown.map((b) => (
        <div
          key={JSON.stringify([b.case, b.repeat, b.prompt])}
          className="recBlock"
        >
          <details className="recPrompt">
            <summary>
              {b.shopper} · Run {b.repeat}
              {b.fit !== "Fits" && " · Control"}
            </summary>
            <p>{b.prompt}</p>
          </details>
          {!b.aligned ? (
            <p>
              Question or repeat differs across platforms. Excluded from totals.
            </p>
          ) : (
            b.pending.length > 0 && (
              <p>
                Awaiting {b.pending.join(", ")}. This set is outside the totals.
              </p>
            )
          )}
          {b.answers.length > 0 && (
            <div className="recColumns" aria-hidden="true">
              <span>Platform</span>
              <span>Explicit pick</span>
              <span>{d.brand}</span>
              <span>Offer</span>
            </div>
          )}
          {b.answers.map((a) => (
            <Products key={a.slot} row={a} />
          ))}
        </div>
      ))}
      {!!d.omitted && <p>{d.omitted} more sets in Platforms &amp; sources.</p>}
      {!historical && d.tests.length > 0 && (
        <div className="recChecks">
          <div className="ldKicker">Next checks · In priority order</div>
          {d.tests.map((t, i) => (
            <details key={t.title} open={i === 0}>
              <summary>
                {i + 1}. {t.title}
              </summary>
              <p>
                {t.hypothesis} {t.action}
              </p>
              <small>{t.slots.join(" · ")}</small>
            </details>
          ))}
        </div>
      )}
      <p>{d.limits}</p>
    </section>
  );
}
