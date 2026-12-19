import { useState, useEffect, useRef } from "react";
import { ArrowUpRight, Download, RefreshCw } from "lucide-react";
import { post } from "../../workspace";

type Check = {
  status: string;
  blend?: string;
  sku?: string;
  price?: string;
  stock?: string;
  id?: string;
  variants?: number;
  options?: number;
  plan?: string;
  home_compostable?: boolean;
  original?: boolean;
  names_decaf?: boolean;
  checkout_link?: boolean;
};
const probes = [
  ["search", "Search", "search_catalog"],
  ["default", "Product only", "get_product"],
  ["selected", "Select House Decaf", "get_product"],
  ["lookup", "Exact variant ID", "lookup_catalog"],
] as const;
export type ProtocolData = {
  origin: string;
  checked: string;
  version: string;
  profile: string;
  agent: string;
  endpoint: string;
  tools: string[];
  capabilities: string[];
  query: string;
  search: string;
  selection: string;
  destination: string;
  browser: string;
  website: string;
  website_checked: string;
  variant: string;
  warnings: string[];
  limits: string;
  rows: string[][];
  checks: Record<(typeof probes)[number][0], Check>;
};
function download(data: ProtocolData) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  a.download = "grind-ucp-" + data.checked.slice(0, 10) + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}
export function Protocols({
  data,
  project,
  readOnly = false,
  revision,
  refresh,
  ask,
  merchant,
}: {
  data: ProtocolData;
  project?: string;
  readOnly?: boolean;
  revision?: string;
  refresh?: () => Promise<void>;
  ask?: () => void;
  merchant?: () => void;
}) {
  const canCheck = !!project && !readOnly;
  const active = useRef(true);
  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
    };
  }, []);
  const [tab, setTab] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { selected, search } = data.checks;
  async function scan() {
    setBusy(true);
    setError("");
    try {
      const response = await post("/api/projects/" + project + "/merchant", {
        action: "protocol",
        revision,
      });
      if (!response.ok) {
        const result = await response.json();
        throw Error(
          typeof result.detail === "string"
            ? result.detail
            : "Could not complete the catalogue check.",
        );
      }
      if (active.current) await refresh?.();
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Could not check Grind’s catalogue.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="competition merchant" aria-busy={busy}>
      {project && (
        <div className="ciHead">
          <div>
            <small>Grind · United Kingdom · UCP {data.version}</small>
            <h1>Commerce protocols</h1>
          </div>
          <button
            aria-label="Export protocol evidence"
            title="Export JSON"
            onClick={() => download(data)}
          >
            <Download />
          </button>
        </div>
      )}
      <div className="mrControls">
        <small>
          {data.origin} · {data.checked.slice(0, 16).replace("T", " ")} UTC
          {readOnly && " · Read only"}
        </small>
        {canCheck && (
          <button disabled={busy} onClick={scan}>
            <RefreshCw />
            {busy ? "Checking Grind…" : "Check Grind catalogue"}
          </button>
        )}
      </div>
      {error && (
        <p className="mrAlert" role="alert">
          {error}
        </p>
      )}
      <nav className="rcTabs" aria-label="Commerce evidence">
        {["Catalogue tests", "Website comparison", "Connection"].map(
          (name, i) => (
            <button
              key={name}
              aria-pressed={tab === i}
              onClick={() => setTab(i)}
            >
              {name}
            </button>
          ),
        )}
      </nav>
      {data.warnings.length > 0 && (
        <ul>
          {data.warnings.map((x) => (
            <li key={x}>{x}</li>
          ))}
        </ul>
      )}
      {tab === 0 && (
        <>
          <div className="ciReason">
            <strong>Can an agent find House Decaf?</strong>
            <p>{data.selection}</p>
            <small>{data.destination}</small>
          </div>
          <div className="ciTable">
            <table>
              <thead>
                <tr>
                  <th>Request</th>
                  <th>10 Pod Box</th>
                  <th>Offer</th>
                </tr>
              </thead>
              <tbody>
                {probes.map(([key, title, method]) => {
                  const row = data.checks[key];
                  return (
                    <tr key={key}>
                      <th>
                        {title}
                        <small>{method}</small>
                      </th>
                      <td
                        className={row.blend === "House Decaf" ? "ciFirst" : ""}
                      >
                        {row.blend || row.status}
                        <small>
                          {row.sku}
                          {row.blend && row.status !== "Returned"
                            ? " · " + row.status
                            : ""}
                        </small>
                      </td>
                      <td>
                        {row.blend
                          ? row.price
                            ? "£" + row.price
                            : "Price unknown"
                          : "Unconfirmed"}
                        <small>{row.stock?.replaceAll("_", " ")}</small>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <h3>What search exposed</h3>
          <p>{data.search}</p>
          {search.variants !== undefined && (
            <p>
              The result included {search.variants} variant records{" "}
              {search.options
                ? "across " + search.options + " advertised blend options"
                : ""}
              .{" "}
              {search.blend === "House Decaf"
                ? "House Decaf appeared within that group."
                : ""}
            </p>
          )}
          <small>
            Position reflects one search inside Grind’s store. Each of the other
            requests starts with a known product or variant ID.
          </small>
          {selected.blend === "House Decaf" && (
            <>
              <h3>Inside the selected variant</h3>
              <section className="ciTest">
                <dl>
                  {[
                    ["Variant ID", selected.id],
                    ["Selling plan", selected.plan],
                    [
                      "Home composting",
                      selected.home_compostable
                        ? "Mentioned in the description"
                        : "Wording not detected",
                    ],
                    [
                      "Nespresso Original",
                      selected.original
                        ? "Mentioned in the description"
                        : "Wording not detected",
                    ],
                    [
                      "Decaf wording",
                      selected.names_decaf
                        ? "In the description and blend name"
                        : "In the blend name. No decaf wording detected in the description.",
                    ],
                    [
                      "Checkout link",
                      selected.checkout_link
                        ? "Present · never opened"
                        : "Not observed",
                    ],
                  ].map(([name, value]) => (
                    <div key={name}>
                      <dt>{name}</dt>
                      <dd>{value}</dd>
                    </div>
                  ))}
                </dl>
              </section>
            </>
          )}
        </>
      )}
      {tab === 1 && (
        <>
          <h3>House Decaf · 10 pods</h3>
          <p>
            Explicit blend selection compared with the{" "}
            <a href={data.variant} target="_blank" rel="noreferrer">
              website offer ↗
            </a>{" "}
            checked on {data.website_checked.slice(0, 10)}.
          </p>
          <div className="ciTable">
            <table>
              <thead>
                <tr>
                  <th>Field</th>
                  <th>Grind UCP</th>
                  <th>Website JSON-LD</th>
                </tr>
              </thead>
              <tbody>
                {data.rows.map(([k, a, b]) => (
                  <tr key={k}>
                    <th>{k}</th>
                    <td>{a}</td>
                    <td>{b}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="ciReason">
            <strong>From catalogue to storefront</strong>
            <p>{data.destination}</p>
            <p>{data.browser}</p>
          </div>
          <div className="ciLinks">
            <a href={data.website} target="_blank" rel="noreferrer">
              Shared page ↗
            </a>
            <a href={data.variant} target="_blank" rel="noreferrer">
              House Decaf URL ↗
            </a>
          </div>
          {merchant && (
            <button onClick={merchant}>
              Review merchant evidence <ArrowUpRight />
            </button>
          )}
        </>
      )}
      {tab === 2 && (
        <>
          <h3>What Grind advertises</h3>
          <p>
            <a href={data.profile} target="_blank" rel="noreferrer">
              Business profile ↗
            </a>{" "}
            · Universal Commerce Protocol {data.version}
          </p>
          <ul>
            {data.capabilities.map((c) => (
              <li key={c}>
                <code>{c}</code>
              </li>
            ))}
          </ul>
          <h3>What the test agent can call</h3>
          <p>
            Shopify’s{" "}
            <a href={data.agent} target="_blank" rel="noreferrer">
              example agent profile ↗
            </a>{" "}
            · GB · No personal shopper data
          </p>
          <p>Model Context Protocol endpoint</p>
          <code>{data.endpoint}</code>
          <ul>
            {data.tools.map((t) => (
              <li key={t}>
                <code>{t}</code>
              </li>
            ))}
          </ul>
          <p>
            Only the three catalogue tools are eligible. The check reads the
            profile, lists tools and runs up to four catalogue requests. It
            cannot create a basket or place an order.
          </p>
          <small>
            Export the evidence to inspect response fingerprints.{" "}
            {canCheck &&
              "A new check replaces this project’s previous protocol results. "}
            Website checks and feed comparisons have their own dates.
          </small>
        </>
      )}
      <p className="sub">{data.limits}</p>
      {ask && (
        <button className="primary" disabled={busy} onClick={ask}>
          Ask about Grind’s catalogue <ArrowUpRight />
        </button>
      )}
    </div>
  );
}
