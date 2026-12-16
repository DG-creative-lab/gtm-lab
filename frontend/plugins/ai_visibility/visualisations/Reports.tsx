import type { Count, Source, Report, Workspace } from "../../../workspace";
import type { Campaign } from "../../../campaign";
import { ChevronRight } from "lucide-react";
import { labels, price } from "../study";
export function Sources({ items }: { items: Source[] }) {
  return (
    <>
      {items.map((s) => (
        <div className="source" key={s.id}>
          <a href={s.url} target="_blank" rel="noreferrer">
            {s.label} ↗
          </a>
          <p>{s.claim}</p>
        </div>
      ))}
    </>
  );
}
function Counts({ rows, campaign }: { rows: Count[]; campaign: Campaign }) {
  return (
    <table>
      <thead>
        <tr>
          <th>Surface</th>
          <th>Buyer</th>
          <th>Reviewed</th>
          <th>Findings</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.surface + r.case}>
            <td>{r.surface}</td>
            <td>{r.shopper || campaign.profiles[r.case]?.label || r.case}</td>
            <td>
              {r.reviewed}/{r.planned}
            </td>
            <td>
              {Object.entries(r.labels).map(([k, v]) => (
                <div key={k}>
                  {labels[k]} × {v}
                </div>
              ))}
              {!r.reviewed ? "—" : ""}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function Findings({ a, campaign }: { a: Report; campaign: Campaign }) {
  return (
    <>
      {a.copy && (
        <>
          <div className="edit">
            <div>
              <small>Current</small>
              {a.copy[0]}
            </div>
            <div>
              <small>Proposed</small>
              {a.copy[1]}
            </div>
          </div>
          <table>
            <thead>
              <tr>
                <th>Available evidence</th>
                <th>Current</th>
                <th>Proposed</th>
              </tr>
            </thead>
            <tbody>
              {a.rows?.map((row) => (
                <tr key={row.depth}>
                  <td>
                    {{
                      summary: "Retail summary",
                      listing: "Full listing",
                      guide: "Listing + brand guide",
                    }[row.depth] || row.depth}
                  </td>
                  <td>{row.current}</td>
                  <td className={row.current !== row.proposed ? "change" : ""}>
                    {row.proposed}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="sub">
            Based on supplied wording annotations. Consumer observations are
            counted separately.
          </p>
        </>
      )}
      {a.rows && !a.copy && (
        <Counts campaign={campaign} rows={a.rows as unknown as Count[]} />
      )}
      {a.offers?.map((o) => (
        <div className="offer" key={o.id}>
          <b>{o.product}</b>
          {price(o.price_minor ?? o.pence ?? 0, a.currency || "GBP")}
        </div>
      ))}
    </>
  );
}
export function Evidence({
  data,
  open,
}: {
  data: Workspace;
  open: () => void;
}) {
  const imported = data.entries.filter((x) => x.origin === "serpapi");
  return (
    <>
      <h1>Evidence</h1>
      <div className="between">
        <p>
          {data.coverage.reviewed} of {data.coverage.planned} consumer answers
          reviewed
        </p>
        <button onClick={open} className="primary">
          Capture queue <ChevronRight />
        </button>
      </div>
      <Counts campaign={data.campaign} rows={data.coverage.rows} />
      <p className="sub">
        Only reviewed consumer answers count. Model trials and provider exports
        stay separate.
      </p>
      <h3>Google provider samples ({imported.length})</h3>
      {imported.map((x) => (
        <details key={x.slot}>
          <summary>
            {x.surface} · {x.prompt}
          </summary>
          <p>
            {[x.observed_at, x.location, x.gl, x.hl]
              .filter(Boolean)
              .join(" · ")}
          </p>
          <b>
            {x.representation === "markdown"
              ? "Reconstructed answer"
              : x.representation?.replaceAll("_", " ") ||
                "Partial snippets"}{" "}
            · Unscored
          </b>
          <p>{x.text}</p>
          {x.sources?.map((url, i) => (
            <p key={i}>{url}</p>
          ))}
        </details>
      ))}
    </>
  );
}
