import { useState } from "react";
import { ArrowUpRight, Download, ArrowRight } from "lucide-react";
import type { Source } from "../../workspace";

type Observation = {
  slot: string;
  task: string;
  label: string;
  surface: string;
  track: string;
  date: string;
  torrie: string;
  grind: string;
  reasons: string[];
  first: boolean;
  grind_first: boolean;
};
type Test = {
  slot?: string;
  task: string;
  title: string;
  priority?: number;
  tasks?: string[];
  why?: string;
  confidence?: string;
  rival?: string;
  guard?: string;
  reconsider?: string;
  signal: string;
  hypothesis: string;
  design: string;
  metric: string;
  stop: string;
  control?: string;
  variant?: string;
  followup?: string;
};
export type CompetitionData = {
  destinations: { torrie: number; grind: number };
  date: string;
  revision: string;
  delta: string;
  basis: string;
  explanation: string;
  observations: Observation[];
  rows: [string, string, string, string][];
  tests: Test[];
  sources: Source[];
  coverage: { label: string; url: string; detail: string }[];
};
function SourceLink({ url, children }: { url: string; children: string }) {
  return (
    <a href={url} target="_blank" rel="noreferrer">
      {children} ↗
    </a>
  );
}
function save(data: CompetitionData) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  link.download = "uk-decaf-comparison.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 3000);
}

function RankedTests({
  merchant,
  tests,
  observations,
  showRecord,
}: {
  merchant?: () => void;
  tests: Test[];
  observations: Observation[];
  showRecord: (slot: string) => void;
}) {
  const [choice, choose] = useState(0);
  const test = tests[choice] ?? tests[0];
  if (!test)
    return (
      <p className="sub">
        No supported test yet. Review a named recommendation and its
        destination, or collect the paired shopper answers.
      </p>
    );
  return (
    <>
      <p className="sub">
        The order reflects shopper risk, available evidence and the effort
        needed to distinguish explanations. The effect on visibility is unknown.
      </p>
      <div
        role="group"
        aria-label="Test priorities"
        className="hypothesisQueue"
      >
        {tests.map((t, i) => (
          <button key={i} aria-pressed={test === t} onClick={() => choose(i)}>
            <span>{i + 1}</span>
            <span>
              {t.title}
              {t.confidence && <small>{t.confidence}</small>}
            </span>
          </button>
        ))}
      </div>
      <section className="ciTest" aria-live="polite">
        <small>
          Priority {test.priority ?? tests.indexOf(test) + 1} · Proposed test
        </small>
        <h4>{test.title}</h4>
        {test.why && <p>{test.why}</p>}
        <div className="ciReason">
          <strong>Observed evidence</strong>
          <p>{test.signal}</p>
          {(test.tasks ?? [test.task]).map((id) => {
            const o = observations.find((r) => r.task === id);
            if (!o) return null;
            return (
              <button key={id} onClick={() => showRecord(o.slot)}>
                {o ? o.label + " · " + o.date : "Supporting answer"}{" "}
                <ArrowUpRight />
              </button>
            );
          })}
        </div>
        {test.control && test.variant && (
          <div className="ciLinks">
            <SourceLink url={test.control}>Original link</SourceLink>
            <ArrowRight />
            <SourceLink url={test.variant}>Variant link</SourceLink>
          </div>
        )}
        {merchant &&
          test.variant ===
            "https://grind.co.uk/products/taster-pack-pods?variant=40922412449849" && (
            <button onClick={merchant}>
              Review landing experiment <ArrowRight />
            </button>
          )}
        <dl>
          {[
            ["Prediction", test.hypothesis],
            ["Alternative", test.rival],
            ["Design", test.design],
            ["Measure", test.metric],
            ["Decision", test.stop],
            ["Safeguard", test.guard],
            ["Reprioritise", test.reconsider],
          ].map(
            ([k, v]) =>
              v && (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ),
          )}
        </dl>
        {test.followup && <p className="sub">{test.followup}</p>}
      </section>
      <p className="sub">
        Before testing an effect, agree the sample size, minimum useful change
        and decision rule. This plan runs no experiments and changes no merchant
        data.
      </p>
    </>
  );
}

export function Competition({
  impact,
  merchant,
  data,
  showRecord,
  ask,
  compact = false,
  ideas = false,
  onTab,
}: {
  data: CompetitionData;
  impact?: () => void;
  merchant?: () => void;
  showRecord: (slot: string) => void;
  ask?: (ideas: boolean) => void;
  compact?: boolean;
  ideas?: boolean;
  onTab?: (ideas: boolean) => void;
}) {
  const [tab, setTab] = useState(ideas ? 2 : 0);
  const { observations, rows, tests, sources, coverage } = data;
  const tabs = [
    "Comparison",
    "Digital coverage",
    "Hypotheses · " + tests.length,
  ];
  return (
    <div className="competition">
      {!compact && (
        <>
          <div className="ciHead">
            <div>
              <small>UK · Decaf pods · Nespresso Original</small>
              <h1>Torrié vs Grind</h1>
            </div>
            <button
              onClick={() => save(data)}
              aria-label="Export competitor evidence"
              title="Export JSON"
            >
              <Download />
            </button>
          </div>
          <p className="sub">
            Public evidence reviewed {data.date} · {observations.length}{" "}
            reviewed {observations.length === 1 ? "answer" : "answers"} in this
            project
          </p>
        </>
      )}
      <nav aria-label="Competitor evidence" className="rcTabs">
        {tabs.map((title, i) => (
          <button
            key={i}
            aria-pressed={tab === i}
            onClick={() => {
              setTab(i);
              onTab?.(i === 2);
            }}
          >
            {title}
          </button>
        ))}
      </nav>
      {tab === 0 && (
        <>
          <h3>What the assistant recommended</h3>
          {observations.length > 0 ? (
            <div className="ciTable">
              <table>
                <thead>
                  <tr>
                    <th>Shopper question</th>
                    <th>Torrié Decaf</th>
                    <th>Grind House Decaf</th>
                  </tr>
                </thead>
                <tbody>
                  {observations.map((o) => (
                    <tr key={o.slot}>
                      <th>
                        <button onClick={() => showRecord(o.slot)}>
                          {o.label} <ArrowUpRight />
                        </button>
                        <small>
                          {o.surface} · {o.track} · {o.date}
                        </small>
                      </th>
                      <td className={o.first ? "ciFirst" : ""}>{o.torrie}</td>
                      <td className={o.grind_first ? "ciFirst" : ""}>
                        {o.grind}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="sub">
              No eligible reviewed answers with product excerpts yet. Collect a
              first response to compare actual choices.
            </p>
          )}
          {observations.length > 0 && (
            <div className="ciReason">
              <strong>Stated reasoning</strong>
              <p>{data.explanation}</p>
              <small>
                The explanation is evidence of what the assistant said. Its
                internal ranking signals are unknown.
              </small>
            </div>
          )}
          <h3>Product and commercial offer</h3>
          <p>
            {data.delta} before delivery. A delivered price comparison requires
            both shipping charges.
          </p>
          <div className="ciTable">
            <table>
              <thead>
                <tr>
                  <th>Evidence</th>
                  <th>
                    <SourceLink url={sources[0].url}>Torrié</SourceLink>
                  </th>
                  <th>
                    <SourceLink url={sources[1].url}>Grind</SourceLink>
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map(([group, k, a, b]) => (
                  <tr key={group + k}>
                    <th>{k}</th>
                    <td>{a}</td>
                    <td>{b}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="sub">
            Grind price · {data.basis}. Certification statements come from the
            brands. See Digital coverage for source links.
          </p>
        </>
      )}
      {tab === 1 && (
        <>
          <h3>Where each offer appears</h3>
          <p>
            Compare the destination, the purchase terms and the evidence behind
            each claim. This is a sample of known pages. It cannot establish
            share of search or which pages influenced a model.
          </p>
          <div className="ciColumns">
            {[
              [0, 3, 5],
              [1, 2, 4],
            ].map((ids, i) => (
              <div key={i}>
                <h4>{i ? "Grind" : "Torrié"}</h4>
                <p>
                  {i ? data.destinations.grind : data.destinations.torrie} of{" "}
                  {observations.length} reviewed answers link to this offer,
                  including mentions.
                </p>
                {ids.map((j) => (
                  <div key={j}>
                    <SourceLink url={sources[j].url}>
                      {sources[j].label}
                    </SourceLink>
                    <p>{sources[j].claim}</p>
                  </div>
                ))}
              </div>
            ))}
          </div>
          <h3>Additional Grind coverage</h3>
          <p className="sub">
            From the current project register. Pack equivalence and stock need
            separate checks. The Torrié marketplace lead is a seller listing,
            not independent endorsement.
          </p>
          {coverage.map((c) => (
            <div key={c.url} className="ciPage">
              <SourceLink url={c.url}>{c.label}</SourceLink>
              <small>{c.detail}</small>
            </div>
          ))}
          {!coverage.length && (
            <p>No additional reviewed pages for this scope.</p>
          )}
        </>
      )}
      {tab === 2 && (
        <>
          <h3>What to test next</h3>
          {impact && (
            <button onClick={impact}>
              Compare intervention impact <ArrowUpRight />
            </button>
          )}
          <RankedTests
            merchant={merchant}
            tests={tests}
            observations={observations}
            showRecord={showRecord}
          />
        </>
      )}
      {ask && (
        <button className="primary" onClick={() => ask(tab === 2)}>
          {tab === 2 ? "Discuss the tests" : "Ask about this comparison"}
          <ArrowUpRight />
        </button>
      )}
    </div>
  );
}
