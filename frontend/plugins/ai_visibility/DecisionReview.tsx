import { useState } from "react";

export type Judgment = {
  n: number;
  quote: string;
  evidence: string;
  limit: string;
  decision: string;
  revision?: string;
  tip?: string;
};

export async function matchingReview(
  snapshot: ArrayBuffer,
): Promise<Judgment[]> {
  const response = await fetch("/terra-review.json");
  if (!response.ok) return [];
  const review = await response.json();
  const digest = await crypto.subtle.digest("SHA-256", snapshot);
  const hex = Array.from(new Uint8Array(digest), (b) =>
    b.toString(16).padStart(2, "0"),
  ).join("");
  return hex === review.snapshotSha256 && Array.isArray(review.reviews)
    ? review.reviews
    : [];
}

function MatchedExample() {
  const [matched, setMatched] = useState(false);
  return (
    <section className="pairDemo">
      <h4>Can a new answer look like an improvement?</h4>
      <p>
        Illustrative retest on one surface. The two original prompts return the
        same results. A third prompt, missing at baseline, now has a suitable
        endorsement.
      </p>
      <div className="filters" role="group" aria-label="Retest comparison">
        <button aria-pressed={!matched} onClick={() => setMatched(false)}>
          All reviewed
        </button>
        <button aria-pressed={matched} onClick={() => setMatched(true)}>
          Matched only
        </button>
      </div>
      <div aria-live="polite">
        <strong>{matched ? "1 of 2 → 1 of 2" : "1 of 2 → 2 of 3"}</strong>
        <p>
          {matched
            ? "No change. One prompt has no baseline, so report it separately."
            : "The apparent gain comes entirely from the extra answer. Switch to matched prompts to check the decision."}
        </p>
      </div>
    </section>
  );
}

export function DecisionReview({ item }: { item: Judgment }) {
  return (
    <div className="judgment">
      <h4>From Terra’s answer</h4>
      <blockquote>“{item.quote}”</blockquote>
      <h4>Evidence check</h4>
      <p>{item.evidence}</p>
      <h4>Limits of the evidence</h4>
      <p>{item.limit}</p>
      <h4>Reviewer’s decision</h4>
      <p>{item.decision}</p>
      {item.revision && (
        <>
          <h4>Suggested revision</h4>
          <p>{item.revision}</p>
          <MatchedExample />
        </>
      )}
      {item.tip && (
        <>
          <h4>Further test</h4>
          <p>{item.tip}</p>
        </>
      )}
    </div>
  );
}
