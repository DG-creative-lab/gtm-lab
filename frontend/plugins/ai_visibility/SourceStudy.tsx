import { useEffect, useState } from "react";

type Row = {
  url: string;
  host: string;
  brandHint: string;
  read: boolean;
  title: string;
  issues: string[];
  mentions: string[];
  matched: boolean;
};
type Study = {
  date: string;
  calls: number;
  hosted: number;
  bridge: number;
  baseline: number;
  sample: number;
  report: {
    hosts: number;
    read: number;
    attempted: number;
    matched: string[];
    alternatives: string[];
    dependent: number;
  };
  steps: { query: string; leads: number; rows: Row[] }[];
  extra: Row[];
  replay: Row & { gtin: string; packs: number[]; pence: number };
};
const tabs = ["UK sellers", "Manufacturers", "Follow-up", "Two extra checks"];

function SourceRow({ row }: { row: Row }) {
  return (
    <div className="retailRow">
      <div>
        <a href={row.url} target="_blank" rel="noreferrer">
          {row.host} ↗
        </a>
        {row.title && <small>{row.title}</small>}
        <small>
          {row.brandHint && "Possible brand site · "}
          {row.read ? row.issues.join(" · ") : "Page could not be verified"}
        </small>
        {row.mentions.length > 0 && (
          <small>Page mentions · {row.mentions.join(", ")}</small>
        )}
      </div>
      <strong>
        {!row.read ? "Unread" : row.matched ? "GTIN match" : "Unmatched"}
      </strong>
    </div>
  );
}

export function SourceStudy() {
  const [data, set] = useState<Study>(),
    [error, fail] = useState(false);
  const [index, change] = useState(0);
  useEffect(() => {
    fetch("/source-discovery.json")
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
        {error ? "Couldn’t open source study." : "Loading evidence…"}
      </p>
    );
  const { report, replay } = data,
    step = data.steps[index];
  const after = data.baseline + report.alternatives.length;
  return (
    <section className="evaluation retailStudy">
      <div className="evalMeta">
        <span>GRIND / UK · SOURCE DISCOVERY</span>
        <span>
          {data.date} · {data.calls} model requests
        </span>
      </div>
      <h1>What remains without MaxiCoffee?</h1>
      <p>
        Only {after} of the original {data.sample} offers have a verified UK
        purchase route without MaxiCoffee. The search found other sellers and
        possible brand sites. One additional check matched a Kimbo barcode, but
        the offer was marked out of stock.
      </p>
      <div className="evalTotals">
        {[
          [data.baseline + " → " + after, "Offers without MaxiCoffee"],
          [report.hosts, "Other sites read"],
          [
            report.read + " / " + report.attempted,
            "Pages read in three rounds",
          ],
          [report.alternatives.length, "Verified replacements"],
        ].map(([n, label]) => (
          <div key={label}>
            <b>{n}</b>
            <small>{label}</small>
          </div>
        ))}
      </div>
      <h3>Why the Kimbo match matters</h3>
      <div className="stress">
        <strong>
          <a href={replay.url} target="_blank" rel="noreferrer">
            Mocafino ↗
          </a>{" "}
          · {replay.packs[0]} capsules · £{(replay.pence / 100).toFixed(2)}
        </strong>
        <p>
          GTIN {replay.gtin} matches the catalogue. The first selection skipped
          this listing after visiting Mocafino for illy. An extra read and a new
          HTML microdata check recovered the match.
        </p>
        <small>{replay.issues.join(" · ")} · Separate diagnostic</small>
      </div>
      <h3>Inspect the searches</h3>
      <div className="filters" role="group" aria-label="Source checks">
        {tabs.map((label, i) => (
          <button
            key={label}
            aria-pressed={index === i}
            onClick={() => change(i)}
          >
            {label}
          </button>
        ))}
      </div>
      <div role="status" className="stress">
        {step ? (
          <>
            <strong>{step.query}</strong>
            <p>
              {step.leads} candidate links · {step.rows.length} attempted ·{" "}
              {step.rows.filter((r) => r.read).length} read
            </p>
          </>
        ) : (
          <>
            <strong>Unused links from the same searches</strong>
            <p>
              Two remaining reads tested a preference for specific ten-packs.
              The rows show the original reader’s decisions before the microdata
              update.
            </p>
          </>
        )}
      </div>
      {(step?.rows ?? data.extra).map((row) => (
        <SourceRow key={row.url} row={row} />
      ))}
      <p className="sub">
        A brand name in a domain suggests a lead. Ownership requires review.
        Page mentions can include other products and do not establish
        compatibility or home compostability.
      </p>
      <h3>How this study ran</h3>
      <p>
        The first request returned {data.hosted} hosted search actions against a
        limit of two. The runner stopped before opening any pages. The recovery
        used {data.bridge} individually metered searches, starting with one of
        the model’s earlier queries. The agent chose the links from search
        results.
      </p>
      <p className="sub">
        The main totals cover the recovery only. The two extra reads and the
        later extraction are separate. A replacement needs an exact barcode, a
        consistent brand, a single decaf ten-pack for Nespresso Original and an
        in-stock UK offer below £6 before delivery. The sample measures reliance
        on sellers, not UK market share.
      </p>
    </section>
  );
}
