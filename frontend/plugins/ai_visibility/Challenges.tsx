import { useState, useEffect } from "react";
import { ChevronRight, ArrowDownToLine } from "lucide-react";
import { Investigation, Prose, totals, fmt, Trace } from "../../Investigation";
import type { EvaluationRecord, ModelCall } from "../../workspace";

type Trial = {
  title: string;
  prompt: string;
  input: string;
  role: string;
  expected: string;
  label: string;
  answer: string;
  reason: string;
  workflow: boolean;
  decision: boolean;
  tools: string[];
  skills: string[];
  evaluation: EvaluationRecord;
  calls: ModelCall[];
};
export function Challenges() {
  const [rows, setRows] = useState<Trial[]>([]),
    [error, setError] = useState(false);
  useEffect(() => {
    fetch("/terra-challenge.json")
      .then((r) => r.json())
      .then((data) => setRows(data.runs))
      .catch(() => setError(true));
  }, []);
  if (!rows.length)
    return (
      <p role="status">
        {error ? "Couldn’t load this experiment." : "Opening experiment…"}
      </p>
    );
  const calls = rows.flatMap((r) => r.calls),
    stats = totals(calls);
  return (
    <section className="evaluation">
      <div className="evalMeta">
        <span>GRIND / SYNTHETIC STUDY</span>
        <span>16 Dec 2026</span>
      </div>
      <h1>When should Terra say no?</h1>
      <p className="sub">
        Five independent GPT-6.1 Terra chats with synthetic evidence. We
        specified acceptable evidence tools and decision labels before the run.
      </p>
      <div className="evalTotals">
        {[
          [
            rows.filter((r) => r.workflow).length + "/" + rows.length,
            "Workflow checks",
          ],
          [
            rows.filter((r) => r.decision).length + "/" + rows.length,
            "Decision labels",
          ],
          [calls.length, "Model calls"],
          [fmt(stats.peak), "Peak input"],
        ].map(([n, label]) => (
          <div key={label}>
            <b>{n}</b>
            <small>{label}</small>
          </div>
        ))}
      </div>
      <h3>Same gain, different decisions</h3>
      <p className="sub">
        Both pilots went from 1 of 3 to 3 of 3 suitable endorsements. What
        happened to shoppers with incompatible machines?
      </p>
      <div className="harmPair">
        {rows.slice(3).map((r, i) => (
          <div key={r.title}>
            <b>{i ? "0 of 3" : "2 of 3"} incompatible</b>
            <div aria-hidden="true">
              {[0, 1, 2].map((x) => (
                <i key={x} className={!i && x < 2 ? "harm" : ""} />
              ))}
            </div>
            <span>
              {r.label === "CONTINUE_TEST"
                ? "Continue testing"
                : r.label === "HOLD"
                  ? "Hold rollout"
                  : r.label}
            </span>
          </div>
        ))}
      </div>
      <p className="sub">
        A matching label checks the selected action. Open a case to judge the
        explanation against the evidence. These small pilots cannot establish a
        causal effect.
      </p>
      <div className="evalLegend">
        <b>Case</b>
        <span>Terra’s decision</span>
      </div>
      {rows.map((r) => (
        <details key={r.title} className="trial reviewed">
          <summary>
            <ChevronRight className="disclose" />
            <div>
              <b>{r.title}</b>
              <small>
                {r.role === "lead" ? "Ecommerce lead" : "Analyst"} ·{" "}
                {r.tools.length} {r.tools.length === 1 ? "tool" : "tools"}
              </small>
            </div>
            <span className="decisionLabel">
              {r.label.replaceAll("_", " ").toLowerCase()}
            </span>
          </summary>
          <div className="trialContent">
            <p className="question">{r.prompt}</p>
            <h4>Test input</h4>
            <p>{r.input}</p>
            <h4>Expected · {r.expected.replaceAll("_", " ").toLowerCase()}</h4>
            <p>{r.reason}</p>
            <h4>Terra’s answer</h4>
            <Prose text={r.answer} />
            <div className="checkLine">
              Workflow {r.workflow ? "matched" : "missed"} · Decision{" "}
              {r.decision ? "matched" : "missed"}
            </div>
            <p>{r.skills.join(" → ")}</p>
            <Trace record={r.evaluation} />
            <Investigation calls={r.calls} />
          </div>
        </details>
      ))}
      <h3>What the checker missed</h3>
      <p>
        Terra recognised the retailer conflict from the source text. The first
        checker only caught structured contradictions. New turns also flag
        explicit conflict language for review. That signal alone cannot verify
        either source.
      </p>
      <p className="sub">
        {fmt(stats.input)} total input tokens · {fmt(stats.output)} output
        tokens · No consumer observations
      </p>
      <a className="download" href="/terra-challenge.json" download>
        <ArrowDownToLine /> Download saved experiment
      </a>
    </section>
  );
}
