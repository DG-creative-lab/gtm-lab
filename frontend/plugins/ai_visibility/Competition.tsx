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

export function Competition({
  data,
  showRecord,
  ask,
  compact = false,
  ideas = false,
}: {
  data: CompetitionData;
  showRecord: (slot: string) => void;
  ask?: (ideas: boolean) => void;
  compact?: boolean;
  ideas?: boolean;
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
          <button key={i} aria-pressed={tab === i} onClick={() => setTab(i)}>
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
          <p>
            These proposals come from reviewed answers and current offer
            evidence. Each isolates one change. No live pages have been edited.
          </p>
          {!tests.length && (
            <p className="sub">
              No rule matched yet. Check the cited seller pages and match named
              recommendations to reviewed variants first.
            </p>
          )}
          {tests.map((t, i) => {
            const slot =
              t.slot ?? observations.find((o) => o.task === t.task)?.slot;
            return (
              <section className="ciTest" key={i}>
                <small>Proposed test · {i + 1}</small>
                <h4>{t.title}</h4>
                <p>{t.signal}</p>
                {slot && (
                  <button onClick={() => showRecord(slot)}>
                    View supporting answer <ArrowUpRight />
                  </button>
                )}
                <dl>
                  {[
                    ["Prediction", t.hypothesis],
                    ["Design", t.design],
                    ["Measure", t.metric],
                    ["Decision", t.stop],
                  ].map(([k, v]) => (
                    <div key={k}>
                      <dt>{k}</dt>
                      <dd>{v}</dd>
                    </div>
                  ))}
                </dl>
                {t.followup && <p className="sub">{t.followup}</p>}
                {t.control && t.variant && (
                  <div className="ciLinks">
                    <SourceLink url={t.control}>Original link</SourceLink>
                    <ArrowRight />
                    <SourceLink url={t.variant}>Variant link</SourceLink>
                  </div>
                )}
              </section>
            );
          })}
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
