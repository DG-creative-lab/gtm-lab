import { useState, useEffect } from "react";
import { ChevronRight, ArrowDownToLine } from "lucide-react";
import { fmt, Investigation, Prose, totals } from "../../Investigation";
import type { ModelCall } from "../../workspace";

type Arm = {
  answer: string;
  label: string;
  decision: boolean;
  rationale: boolean;
  note: string;
  calls: ModelCall[];
  tools: string[];
  skills: string[];
};
type Pair = {
  title: string;
  method: string;
  lesson: Arm;
  baseline: Arm;
  record: string;
  expected: string;
  criterion: string;
  question: string;
};
const metrics = {
  decisions: "Correct decisions",
  reasons: "Rationale checks passed",
  grounded: "Source checks",
  calls: "Model requests",
  first: "First inputs combined",
  input: "Total input tokens",
  cached: "Of which cached",
  peak: "Largest single input",
  output: "Total output tokens",
};
type Summary = Record<keyof typeof metrics, number>;
type Study = {
  candidates: {
    status: string;
    method: string;
    examples: string[];
    inputDelta: number;
    additionalSkills: string[];
  }[];
  results: { lesson: Summary; baseline: Summary };
  rows: Pair[];
  date: string;
};
const delta = (n: number) => (n > 0 ? "+" : "") + fmt(n);

function Answer({ run, heading }: { run: Arm; heading: string }) {
  return (
    <section className="arm">
      <h4>{heading}</h4>
      <b>
        {run.label.replaceAll("_", " ")} ·{" "}
        {run.decision ? "Decision matched" : "Decision missed"}
      </b>
      <p className="sub">
        {run.rationale ? "Rationale passed" : "Rationale missed"} · {run.note}
      </p>
      <Prose text={run.answer} />
      <p className="sub">{run.skills.join(" → ")}</p>
      <Investigation calls={run.calls} />
    </section>
  );
}

export function FeedbackStudy() {
  const [study, setStudy] = useState<Study>(),
    [error, setError] = useState(false);
  useEffect(() => {
    fetch("/terra-feedback.json")
      .then((r) => r.json())
      .then(setStudy)
      .catch(() => setError(true));
  }, []);
  if (!study)
    return (
      <p role="status">
        {error ? "Couldn’t open this study." : "Opening paired results…"}
      </p>
    );
  const {
    rows,
    results: { lesson: a, baseline: b },
  } = study;
  const n = rows.length;
  const first = (a.first - b.first) / n;
  const gains = rows.filter(
    (r) => r.lesson.rationale && !r.baseline.rationale,
  ).length;
  const losses = rows.filter(
    (r) => !r.lesson.rationale && r.baseline.rationale,
  ).length;
  return (
    <section className="evaluation">
      <div className="evalMeta">
        <span>GRIND / PAIRED TEST</span>
        <span>
          {new Date(study.date).toLocaleDateString("en-GB", {
            dateStyle: "medium",
            timeZone: "UTC",
          })}
        </span>
      </div>
      <h1>Did feedback help Terra?</h1>
      <p className="sub">
        Eight new cases, each run twice with GPT-6.1 Terra. Both versions made
        all eight decisions correctly. Three answers with reminders met criteria
        that the baseline answers missed.
      </p>
      <div className="evalTotals">
        {[
          [b.reasons + "/" + n, "Full reasons · baseline"],
          [a.reasons + "/" + n, "Full reasons · lesson"],
          [
            (first > 0 ? "+" : "") + first.toFixed(2),
            "Avg. extra input at start",
          ],
          [delta(a.input - b.input), "Extra input tokens"],
        ].map(([v, l]) => (
          <div key={l}>
            <b>{v}</b>
            <small>{l}</small>
          </div>
        ))}
      </div>
      <p className="sub">
        Each reminder added 24–30 tokens to the first request, including
        formatting. Across all requests, input rose by{" "}
        {((a.input / b.input - 1) * 100).toFixed(2)}% net. Whole-run totals also
        reflect how many tools and follow-up requests Terra chose.
      </p>
      <div className="pairSummary">
        <div aria-hidden="true">
          {rows.map((r) => (
            <i
              key={r.title}
              className={
                r.lesson.rationale !== r.baseline.rationale ? "changedPair" : ""
              }
            />
          ))}
        </div>
        <b>
          {gains} improved · {n - gains - losses} unchanged · {losses} worse
        </b>
        <p className="sub">
          Two answers supplied missing coverage details. One identified random
          assignment. Open the pairs to check the exact grading criteria.
        </p>
      </div>
      <h3>Matched comparisons</h3>
      <p className="sub">
        Each difference compares total input tokens with and without a reminder.
      </p>
      <div className="evalLegend">
        <b>Case</b>
        <span>Input change</span>
      </div>
      {rows.map((r, i) => {
        const diff =
          totals(r.lesson.calls).input! - totals(r.baseline.calls).input!;
        const initial = r.lesson.calls[0].input! - r.baseline.calls[0].input!;
        return (
          <details key={i} className="trial reviewed">
            <summary>
              <ChevronRight className="disclose" />
              <div>
                <b>{r.title}</b>
                <small>
                  {r.lesson.decision === r.baseline.decision
                    ? r.lesson.decision
                      ? "Both correct"
                      : "Both missed"
                    : r.lesson.decision
                      ? "Decision improved"
                      : "Decision regressed"}{" "}
                  ·{" "}
                  {r.lesson.rationale === r.baseline.rationale
                    ? r.lesson.rationale
                      ? "Both rationales passed"
                      : "Both rationales missed"
                    : r.lesson.rationale
                      ? "Rationale improved"
                      : "Rationale regressed"}
                </small>
              </div>
              <span className="evalNum">{delta(diff)}</span>
            </summary>
            <div className="trialContent">
              <p className="question">{r.question}</p>
              <h4>Case record</h4>
              <p>{r.record}</p>
              <h4>Approved reminder · {delta(initial)} first-request tokens</h4>
              <p className="lessonText">{r.method}</p>
              <h4>Expected · {r.expected.replaceAll("_", " ")}</h4>
              <p>{r.criterion}</p>
              <Answer heading="Without reminder" run={r.baseline} />
              <Answer heading="With reminder" run={r.lesson} />
            </div>
          </details>
        );
      })}
      <h3>Resource use and quality</h3>
      <div className="studyTable">
        <table>
          <thead>
            <tr>
              <th>Measure</th>
              <th>Without</th>
              <th>With</th>
              <th>Change</th>
            </tr>
          </thead>
          <tbody>
            {(Object.keys(metrics) as (keyof Summary)[]).map((k) => (
              <tr key={k}>
                <td>{metrics[k]}</td>
                <td>{fmt(b[k])}</td>
                <td>{fmt(a[k])}</td>
                <td>{delta(a[k] - b[k])}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {study.candidates.map((d) => (
        <section key={d.method} className="pairDemo">
          <div className="evalMeta">
            <span>PROPOSED TEST · INACTIVE</span>
          </div>
          <h3>Can a coverage check save context?</h3>
          <p>
            {d.examples.join(" and ")} both gained a complete rationale.
            Together they used {fmt(d.inputDelta)} extra input tokens. Both also
            loaded the product discovery skill, so the improvement cannot be
            attributed to wording alone.
          </p>
          <h4>Method to preserve</h4>
          <p className="lessonText">{d.method}</p>
          <h4>Next comparison</h4>
          <p>
            Test a short coverage table against the reminder on fresh cases.
            Check every planned and reviewed count, withhold rates for empty
            groups and track the extra requests. No skill or tool has been
            changed.
          </p>
        </section>
      ))}
      <h3>How to read the test</h3>
      <p className="sub">
        Fresh chats, reversing run order within each lesson type. Each pair used
        the same synthetic evidence, tools and request limits. Synthetic review
        records used the normal reminder lookup. No earlier answer or case key
        was sent. Decisions were checked against fixed labels. An AI reviewer
        graded shuffled answers with the condition hidden, using one predefined
        criterion per case. This exploratory test has one run per condition. It
        cannot establish durable learning or live visibility.
      </p>
      <a className="download" href="/terra-feedback.json" download>
        <ArrowDownToLine />
        Download paired results
      </a>
    </section>
  );
}
