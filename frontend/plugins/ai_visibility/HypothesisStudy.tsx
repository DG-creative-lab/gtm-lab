import { useState, useEffect } from "react";

type Idea = {
  title: string;
  prediction: string;
  rival: string;
  comparison: string;
  metric: string;
  refutation: string;
  safeguard: string;
  priority: string;
  evidence: string[];
};
type Exercise = {
  requests: number;
  model: string;
  brief: string;
  facts: Record<string, string>;
  ideas: Idea[];
  reconsider: string;
  landingPositions: number[];
};
const review = [
  "The first prediction compares regular House on one URL with House Decaf on the other. Use House Decaf displays per assigned visit for both URLs. Separate fresh sessions from returning sessions.",
  "The metric captures the SKU but misses the destination. Count how often PODTRIAL-D arrives with only a shared link per request. Report missing responses separately.",
  "The matched prompt design is useful. Define one completed answer as the unit, include absences and keep failed requests separate. Reserve new paraphrases for confirmation.",
];

export function HypothesisStudy() {
  const [data, set] = useState<Exercise>(),
    [error, fail] = useState(false),
    [index, change] = useState(0);
  useEffect(() => {
    fetch("/hypothesis-study.json")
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
        {error ? "Couldn’t load the exercise." : "Loading hypotheses…"}
      </p>
    );
  const idea = data.ideas[index];
  return (
    <section className="evaluation retailStudy competition">
      <div className="evalMeta">
        <span>GRIND / UK · HYPOTHESIS DESIGN</span>
        <span>
          {data.model} · {data.requests} model requests
        </span>
      </div>
      <h1>Which test did the agent choose first?</h1>
      <p>
        The agent chose to check the blend on arrival. It cited the reviewed
        recommendation, HTML buy links and visible selection together. Its first
        two measurements need revision before testing.
      </p>
      <p className="sub">
        This saved exercise supplied eight public observations and withheld the
        campaign’s proposed tests. The model had one read-only tool. No live
        search, page change or experiment took place.
      </p>
      <div className="filters" role="group" aria-label="Agent proposals">
        {["1 · Landing", "2 · Catalogue", "3 · Visibility"].map((name, i) => (
          <button
            key={name}
            aria-pressed={index === i}
            onClick={() => change(i)}
          >
            {name}
          </button>
        ))}
      </div>
      <section aria-live="polite">
        <div className="stress">
          <strong>Review before testing</strong>
          <p>{review[index]}</p>
        </div>
        <div className="ciTest">
          <small>Original agent proposal</small>
          <h3>{idea.title}</h3>
          <p>{idea.priority}</p>
          <dl>
            {[
              ["Prediction", idea.prediction],
              ["Alternative", idea.rival],
              ["Comparison", idea.comparison],
              ["Measure", idea.metric],
              ["Refutation", idea.refutation],
              ["Safeguard", idea.safeguard],
            ].map(([name, value]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
          <h4>Cited evidence</h4>
          {idea.evidence.map((id) => (
            <p className="sub" key={id}>
              <strong>{id}</strong> · {data.facts[id]}
            </p>
          ))}
        </div>
      </section>
      <h3>What would change the order?</h3>
      <p>{data.reconsider}</p>
      <details>
        <summary>Brief and all eight observations</summary>
        <p>{data.brief}</p>
        {Object.entries(data.facts).map(([key, value]) => (
          <p key={key}>
            {key} · {value}
          </p>
        ))}
      </details>
      <p className="sub">
        One case tests whether the agent can form plausible explanations from
        supplied evidence. The citation check only verifies the referenced facts
        exist. The measurement review is qualitative. No causal effect has been
        measured.
      </p>
    </section>
  );
}
