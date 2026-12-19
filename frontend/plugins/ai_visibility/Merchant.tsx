import { LandingEvidence, type LandingResult } from "./LandingStudy";
import { useState } from "react";
import { Download, RefreshCw, ArrowUpRight, Upload } from "lucide-react";
import { post } from "../../workspace";

type Brand = "grind" | "torrie";
type Target = Brand | "variant";
type PageCheck = {
  error?: string;
  schema: string;
  variants: number;
  group: string;
  sku: string;
  gtin: string;
  price: string;
  currency: string;
  stock: string;
  canonical: string;
  link: string;
  buy: string;
  ucp: boolean;
};
type Feed = {
  status: string;
  at?: string;
  line?: number;
  issues?: string[];
  unknown?: string[];
};
export type MerchantData = {
  variant_probe?: { state: string; advice: string };
  landing_result?: LandingResult | null;
  urls: Record<Target, string>;
  pages: Record<Target, PageCheck>;
  feeds: Record<Brand, Feed>;
  revision: string;
  checked: string;
  origin: string;
  summary: string;
  inspection: string;
  warnings: string[];
};
const brands = ["grind", "torrie"] as const;
const labels = { grind: "Grind", torrie: "Torrié", variant: "House Decaf" };
const rows: [string, (p: PageCheck) => string][] = [
  [
    "JSON-LD",
    (p) =>
      p.schema === "ProductGroup"
        ? p.schema + " · " + p.variants + " variants"
        : p.schema,
  ],
  ["Group ID", (p) => p.group || "Not observed"],
  ["SKU", (p) => p.sku],
  ["GTIN", (p) => p.gtin],
  [
    "Offer",
    (p) => (p.price && p.currency ? p.price + " " + p.currency : "Unconfirmed"),
  ],
  ["Availability", (p) => p.stock.replaceAll("_", " ")],
  ["Canonical", (p) => p.canonical],
  ["UCP link", (p) => (p.ucp ? "Advertised" : "Not observed")],
  ["HTML buy link", (p) => p.buy],
];
function download(data: MerchantData) {
  const link = document.createElement("a");
  link.download = "merchant-readiness-" + data.checked.slice(0, 10) + ".json";
  link.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 3000);
}

export function Merchant({
  data,
  project,
  saved,
  ask,
  research,
  simulate,
  discuss,
}: {
  data: MerchantData;
  project?: string;
  saved?: (next: MerchantData) => void;
  ask?: () => void;
  research?: () => void;
  simulate?: () => void;
  discuss?: () => void;
}) {
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const { pages, urls } = data;
  const [selection, setSelection] = useState({ grind: "", variant: "" });
  async function run(
    action: "landing" | "scan" | "import" | "clear" | "observe",
    brand?: Brand,
    file?: File,
  ) {
    setError("");
    setBusy(action);
    try {
      if (file && file.size > 1000000) throw Error("Select a file up to 1 MB.");
      const content = file
        ? new TextDecoder("utf-8", { fatal: true }).decode(
            await file.arrayBuffer(),
          )
        : "";
      const response = await post("/api/projects/" + project + "/merchant", {
        action,
        brand,
        content,
        revision: data.revision,
        selection: action === "observe" ? selection : undefined,
      });
      const result = await response.json();
      if (!response.ok)
        throw Error(
          typeof result.detail === "string"
            ? result.detail
            : "Check your file and try again.",
        );
      saved?.(result);
      if (action === "scan" || action === "observe")
        setSelection({ grind: "", variant: "" });
    } catch (e) {
      setError(
        e instanceof TypeError
          ? "Check the connection and use a UTF-8 file."
          : e instanceof Error
            ? e.message
            : "Check failed.",
      );
    } finally {
      setBusy("");
    }
  }
  return (
    <div className="competition merchant" aria-busy={!!busy}>
      {project && (
        <div className="ciHead">
          <div>
            <small>UK · Decaf pods · 10 per box</small>
            <h1>Merchant readiness</h1>
          </div>
          <button
            title="Export evidence"
            aria-label="Export merchant evidence"
            onClick={() => download(data)}
          >
            <Download />
          </button>
        </div>
      )}
      <div className="mrControls">
        <small>
          {data.origin} ·{" "}
          {new Date(data.checked).toISOString().slice(0, 16).replace("T", " ")}{" "}
          UTC
        </small>
        {project && (
          <button
            disabled={!!busy || data.variant_probe?.state === "restricted"}
            onClick={() => run("scan")}
          >
            <RefreshCw />
            {busy === "scan" ? "Checking…" : "Check 3 pages"}
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="mrAlert">
          {error}
        </p>
      )}
      <div className="ciReason">
        <strong>What shoppers saw</strong>
        <p>{data.inspection}</p>
        <small>
          The three-page scan reads HTML only. Rerunning it clears the browser
          observation and marks feed checks for reimport.
        </small>
      </div>
      <h3>Grind purchase links</h3>
      {research && (
        <button className="primary" onClick={research} disabled={!!busy}>
          Research live product links <ArrowUpRight />
        </button>
      )}
      <p>{data.summary}</p>
      {(["grind", "variant"] as const).map((k) => (
        <div className="ciPage" key={k}>
          <a href={urls[k]} target="_blank" rel="noreferrer">
            {k === "grind" ? "Shared page" : "House Decaf URL"} ↗
          </a>
          <div>
            {pages[k].error || pages[k].buy}
            <small>
              {pages[k].canonical && "Canonical · " + pages[k].canonical}
            </small>
          </div>
        </div>
      ))}
      {project && (
        <details>
          <summary>Record a browser check</summary>
          <p>
            Open the links above in separate fresh sessions. After loading, read
            the blend beside the intensity before clicking any option. This
            replaces the displayed observation.
          </p>
          {(["grind", "variant"] as const).map((key) => (
            <div key={key} className="mrControls">
              <label htmlFor={"blend-" + key}>
                {key === "grind" ? "Shared page" : "House Decaf URL"}
              </label>
              <select
                id={"blend-" + key}
                disabled={!!busy}
                value={selection[key]}
                onChange={(e) =>
                  setSelection({ ...selection, [key]: e.target.value })
                }
              >
                <option value="">Choose visible blend</option>
                {["House", "House Decaf", "Other blend", "Unclear"].map((b) => (
                  <option key={b}>{b}</option>
                ))}
              </select>
            </div>
          ))}
          <button
            disabled={!!busy || !selection.grind || !selection.variant}
            onClick={() => run("observe")}
          >
            Save observation
          </button>
        </details>
      )}
      <h3>Controlled landing experiment</h3>
      {data.landing_result && <LandingEvidence result={data.landing_result} />}
      {data.variant_probe && <p>{data.variant_probe.advice}</p>}
      {project && data.variant_probe?.state !== "restricted" && (
        <details className="landingPlan">
          <summary>Review the eight-visit protocol</summary>
          <p>
            Compare the shared ten-pack link with the House Decaf selector. Four
            empty Chromium sessions open both links, alternating which goes
            first. Count confirmed House Decaf selections per assigned visit,
            with repeats reported separately.
          </p>
          <p className="sub">
            Read-only · Up to eight public page visits plus static assets ·
            Allow several minutes. Run only when the store permits access. A new
            run replaces the project result. A page rescan clears it. Export to
            keep a copy.
          </p>
          <div className="mrControls">
            <button disabled={!!busy} onClick={() => run("landing")}>
              {busy === "landing"
                ? "Checking the two links…"
                : "Run landing experiment"}
            </button>
          </div>
        </details>
      )}
      {simulate && (
        <>
          <h3>Storefront simulation</h3>
          <p className="sub">
            Explore a Decaf link with and without a saved preference. These
            local checks stay separate from project evidence.
          </p>
          <div className="mrControls">
            <button onClick={simulate}>
              Open simulation <ArrowUpRight />
            </button>
            {discuss && (
              <button onClick={discuss}>Ask the agent about the rules</button>
            )}
          </div>
        </>
      )}
      <h3>Structured product data</h3>
      <div className="ciTable">
        <table>
          <thead>
            <tr>
              <th>Page signal</th>
              {brands.map((k) => (
                <th key={k}>
                  <a href={urls[k]} target="_blank" rel="noreferrer">
                    {labels[k]} ↗
                  </a>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(([name, value]) => (
              <tr key={name}>
                <th>{name}</th>
                {brands.map((k) => (
                  <td key={k}>
                    {pages[k].error ? "Unavailable" : value(pages[k])}
                  </td>
                ))}
              </tr>
            ))}
            <tr>
              <th>Offer URL</th>
              {brands.map((k) => (
                <td key={k}>
                  {pages[k].link ? (
                    <a href={pages[k].link} target="_blank" rel="noreferrer">
                      {k === "grind"
                        ? "Variant " + pages[k].link.split("variant=")[1]
                        : "Decaf page"}{" "}
                      ↗
                    </a>
                  ) : (
                    "Unavailable"
                  )}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
      <p className="sub">
        A shared canonical can cover several variants. A UCP link advertises a
        protocol endpoint. Neither proves that an assistant used a feed.
      </p>
      {data.warnings.length > 0 && (
        <>
          <h4>Needs review</h4>
          <ul>
            {data.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </>
      )}
      <h3>Merchant feeds</h3>
      <p>
        Compare each merchant’s own export with its page. A matching row cannot
        confirm platform approval or distribution.
      </p>
      {project && (
        <details>
          <summary>Export format and privacy</summary>
          <p>
            Use an authorised UTF-8 CSV or TSV with up to 5,000 rows and 1 MB.
            Include <code>id, title, link, price, availability</code>. Optional
            columns are <code>sku, brand, item_group_id, gtin</code>. Use a
            price like 4.75 GBP and availability like in_stock.
          </p>
          <p>
            Only the check results, row number, timestamps and file fingerprint
            are saved locally. Imported links are never opened. Reimport after
            refreshing pages. A new check replaces the previous result for this
            merchant.
          </p>
        </details>
      )}
      <div className="ciColumns">
        {brands.map((k) => {
          const f = data.feeds[k];
          return (
            <div key={k}>
              <h4>{labels[k]}</h4>
              <p>{f.status}</p>
              {f.at && (
                <small>
                  Imported {f.at.slice(0, 10)}{" "}
                  {f.line ? "· Line " + f.line : ""}
                </small>
              )}
              {f.issues?.map((i) => (
                <p key={i} className="mrAlert">
                  {i}
                </p>
              ))}
              {f.unknown?.map((i) => (
                <small key={i}>{i}</small>
              ))}
              {project && (
                <div className="mrControls">
                  <label>
                    <Upload size={16} />
                    Compare export
                    <input
                      type="file"
                      aria-label={"Compare " + labels[k] + " export"}
                      disabled={!!busy}
                      accept=".csv,.tsv,.txt"
                      onChange={(event) => {
                        const file = event.target.files?.[0];
                        event.target.value = "";
                        if (file) void run("import", k, file);
                      }}
                    />
                  </label>
                  {f.at && (
                    <button disabled={!!busy} onClick={() => run("clear", k)}>
                      Clear result
                    </button>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
      {error && <p className="mrAlert">{error}</p>}
      {ask && (
        <button className="primary" onClick={ask} disabled={!!busy}>
          Ask about readiness <ArrowUpRight />
        </button>
      )}
    </div>
  );
}
