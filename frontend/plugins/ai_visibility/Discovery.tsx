import { workspaceFetch } from "../../workspace";
import { LinkedOffers, type Feedback } from "./LinkedOffers";
import { useState } from "react";
import {
  Products,
  VariantInputs,
  readVariants,
  type Variant,
  type Identity,
} from "./Products";
import {
  ArrowUpRight,
  Download,
  RefreshCw,
  Plus,
  ScanSearch,
  GitCompareArrows,
} from "lucide-react";

export type Finding = {
  kind: string;
  match: string;
  pack: number | null;
  price: string;
  availability: string;
  note: string;
  checked?: string;
  reviewer?: string;
  one_off?: boolean | null;
  one_off_price?: string;
  variants?: Variant[];
};
type Check = {
  at: string;
  status: string;
  signals: string[];
  barcodes?: string[];
  offers: {
    selector?: string;
    gtin?: string;
    blend: string;
    sku: string;
    price: string;
    availability: string;
  }[];
  digest: string;
};
type Page = {
  label: string;
  url: string;
  origin: string;
  via: string;
  search_query: string;
  discovered: string;
  finding: Finding | null;
  check: Check | null;
  last_successful_check?: Check | null;
};
export type Board = {
  selection?: string | null;
  feedback: Feedback;
  revision: string;
  supported: boolean;
  identity: Identity | null;
  queries: Record<string, string>;
  pages: Page[];
  indexes: Record<string, Check>;
  scope_notes: Record<string, string>;
  cautions: Record<string, string>;
};
const shop = (kind?: string) => kind === "Brand" || kind === "Retailer";
function group(p: Page) {
  if (!p.finding) return "New";
  if (p.finding.match === "Different product") return "Excluded";
  if (shop(p.finding.kind)) return "Sellers";
  return p.finding.kind === "Comparison" ? "Comparisons" : "Discussion";
}

export function Discovery({
  pilot,
  board,
  id,
  subject,
  open,
  changed,
  matching,
  showMatching,
  selectSources,
  ask,
}: {
  pilot?: boolean;
  board: Board;
  id: string;
  subject: string;
  open: (slot: string) => void;
  changed: (next: Board) => void;
  matching: boolean;
  showMatching: (on: boolean) => void;
  selectSources?: () => void;
  ask: () => void;
}) {
  const [filter, setFilter] = useState("All");
  const [panel, setPanel] = useState("");
  const [urls, setUrls] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [kind, setKind] = useState("");
  const [match, setMatch] = useState("");
  const [oneOff, setOneOff] = useState("");
  const pages = board.pages;
  const count = (key: string) => pages.filter((p) => group(p) === key).length;
  const issues = Object.keys(board.cautions).length;
  const rows = pages.filter(
    (p) =>
      filter === "All" ||
      (filter === "Check" ? board.cautions[p.url] : filter === group(p)),
  );
  const last = Object.values(board.indexes)[0]?.at;
  function toggle(key: string) {
    setStatus("");
    setError("");
    setPanel(panel === key ? "" : key);
  }
  async function run(action: string, body: object = {}, key = "") {
    setBusy(true);
    setError("");
    setStatus("");
    try {
      const res = await workspaceFetch("/api/projects/" + id + "/discovery", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(key ? { "X-SerpApi-Key": key } : {}),
        },
        body: JSON.stringify({ revision: board.revision, action, ...body }),
      });
      const data = await res.json();
      if (!res.ok)
        throw Error(
          typeof data.detail === "string"
            ? data.detail
            : data.detail?.[0]?.msg || "Check the page URL and evidence.",
        );
      const next: Board = data;
      changed(next);
      setPanel("");
      setFilter(
        ["add", "search", "categories"].includes(action) ? "New" : "All",
      );
      setStatus(
        action === "scan"
          ? Object.values(next.indexes).filter((c) => c.digest).length +
              " of 2 indexes read · " +
              next.pages.filter((p) => p.check?.digest).length +
              " pages read · " +
              next.pages.filter((p) => p.check && !p.check.digest).length +
              " unavailable · " +
              (next.pages.length - pages.length) +
              (next.pages.length - pages.length === 1
                ? " new link"
                : " new links")
          : action === "check_response"
            ? "Source added to the review queue. The original answer is unchanged."
            : action === "confirm_offer"
              ? "Offers added. Linked answers have been checked against the updated catalogue."
              : action === "review"
                ? "Review saved to this project."
                : "Added " + (next.pages.length - pages.length) + " new links.",
      );
      if (action === "add") setUrls("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save discovery.");
    } finally {
      setBusy(false);
    }
  }
  if (matching && board.identity)
    return (
      <Products
        key={board.revision}
        identity={board.identity}
        id={id}
        revision={board.revision}
        back={() => showMatching(false)}
        review={(url) => {
          const f = pages.find((p) => p.url === url)?.finding;
          setKind(f?.kind || "Retailer");
          setMatch(f?.match || "Product family");
          setOneOff(f?.one_off == null ? "" : f.one_off ? "yes" : "no");
          setPanel(url);
          setFilter("All");
          setStatus("");
          setError("");
          showMatching(false);
        }}
      />
    );
  function download() {
    const a = document.createElement("a");
    const url = URL.createObjectURL(
      new Blob([JSON.stringify({ project: id, subject, ...board }, null, 2)], {
        type: "application/json",
      }),
    );
    a.href = url;
    a.download = "digital-coverage.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return (
    <div className="discovery">
      <div className="dcTitle">
        <div>
          <small>{subject}</small>
          <h1>Digital coverage</h1>
        </div>
        <button
          aria-label="Export digital coverage"
          title="Export JSON"
          onClick={download}
        >
          <Download />
        </button>
      </div>
      <p className="dcIntro">
        Where can shoppers buy this product, and who talks about it? Each record
        covers one page. Prices and order options reflect the review date. Check
        delivery separately.
      </p>
      <LinkedOffers board={board} run={run} busy={busy} open={open} />
      <div className="dcStats">
        {[
          [pages.length, "Source pages"],
          [count("Sellers"), "Seller pages"],
          [count("Discussion"), "Discussions"],
          [issues, "To check"],
        ].map(([n, label], i) => (
          <button
            key={label}
            aria-pressed={
              filter === ["All", "Sellers", "Discussion", "Check"][i]
            }
            onClick={() =>
              setFilter(["All", "Sellers", "Discussion", "Check"][i])
            }
          >
            <b>{n}</b>
            <span>{label}</span>
          </button>
        ))}
      </div>
      <div className="dcActions">
        {pilot && <small>Saved sources · Live checks disabled</small>}
        {!pilot && board.supported && (
          <button
            className="primary"
            disabled={busy}
            onClick={() => run("scan")}
          >
            <RefreshCw />
            Check public pages
          </button>
        )}
        {board.identity && (
          <button disabled={busy} onClick={() => showMatching(true)}>
            <GitCompareArrows />
            Compare products
          </button>
        )}
        <button disabled={busy || pilot} onClick={() => toggle("add")}>
          <Plus />
          Find & add sources
        </button>
        {!pilot && selectSources && (
          <button disabled={busy} onClick={selectSources}>
            <ScanSearch />
            Select research sources
            <ArrowUpRight />
          </button>
        )}
        <button disabled={busy} onClick={ask}>
          Ask the agent
          <ArrowUpRight />
        </button>
      </div>
      {board.supported && (
        <div className="dcMeta">
          {last
            ? "Last check · " + new Date(last).toLocaleString("en-GB") + "."
            : "Includes dated UK research."}{" "}
          Checks read Grind and All Decaf indexes plus up to 12 public pages.
          Community links require manual review.
        </div>
      )}
      {last && (
        <details className="dcIndex">
          <summary>Index results</summary>
          {Object.entries(board.indexes).map(([url, c]) => (
            <p key={url}>
              <a href={url} target="_blank" rel="noreferrer">
                {new URL(url).hostname}
              </a>{" "}
              · {c.status}
            </p>
          ))}
          <p>
            Page signals may belong to other variants. A failed request leaves
            the previous finding intact.
          </p>
        </details>
      )}
      <div role="status">{busy ? "Working on this project…" : status}</div>
      {error && panel === "" && <p role="alert">{error}</p>}
      {panel === "add" && (
        <div className="dcEdit">
          <strong>Search public sources</strong>
          {board.supported && (
            <>
              <p>
                Read MaxiCoffee UK and Chimney Fire decaf categories. Add new
                candidate links to the project for review. Frozen forecasts stay
                unchanged.
              </p>
              <button disabled={busy} onClick={() => run("categories")}>
                <RefreshCw /> Check competitor categories
              </button>
            </>
          )}
          <p>
            Each query opens in Google. Check the results and paste candidate
            links below.
          </p>
          {Object.entries(board.queries).map(([k, q]) => (
            <a
              key={k}
              href={
                "https://www.google.com/search?q=" +
                encodeURIComponent(q) +
                (board.supported ? "&gl=uk&hl=en" : "")
              }
              target="_blank"
              rel="noreferrer"
            >
              <ScanSearch />
              {k} · {q}
            </a>
          ))}
          {board.supported && (
            <details>
              <summary>Search directly with SerpApi</summary>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const data = new FormData(e.currentTarget);
                  e.currentTarget.reset();
                  void run(
                    "search",
                    { category: data.get("category") },
                    String(data.get("key")),
                  );
                }}
              >
                <label>
                  UK search
                  <select name="category">
                    {Object.entries(board.queries).map(([k, q]) => (
                      <option key={k} value={k}>
                        {k} · {q}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  SerpApi key
                  <input
                    name="key"
                    type="password"
                    required
                    minLength={20}
                    maxLength={128}
                    autoComplete="off"
                  />
                </label>
                <p>
                  Sends one selected query and your key to SerpApi. Uses your
                  search quota. Only new result links are saved for review. The
                  key is discarded after this request.
                </p>
                <button className="primary" disabled={busy}>
                  Run one UK search
                </button>
              </form>
            </details>
          )}
          <label>
            Public HTTPS pages, one per line
            <textarea
              value={urls}
              onChange={(e) => setUrls(e.target.value)}
              placeholder="https://…"
            />
          </label>
          <label>
            Or load a SerpApi Google results file
            <input
              type="file"
              accept=".json"
              onChange={async (e) => {
                const f = e.target.files?.[0];
                if (!f) return;
                try {
                  if (f.size > 4000000) throw Error();
                  const results = JSON.parse(await f.text()).organic_results;
                  const links = results
                    .map((r: { link?: string }) => r.link)
                    .filter(
                      (url: unknown) =>
                        typeof url === "string" && url.startsWith("https://"),
                    );
                  if (!links.length) throw Error();
                  setError("");
                  setUrls(links.join("\n"));
                } catch {
                  setError(
                    "Choose Google results JSON under 4 MB with organic HTTPS links.",
                  );
                }
              }}
            />
          </label>
          <p>
            Review URLs before saving. Keep personal data out. Only product
            selectors are retained in query strings. Up to 50 pages per project.
          </p>
          {error && <p role="alert">{error}</p>}
          <button
            className="primary"
            disabled={busy || !urls.trim()}
            onClick={() =>
              run("add", { urls: urls.split(/\s+/).filter(Boolean) })
            }
          >
            Add for review
          </button>
          <button onClick={() => toggle("add")}>Cancel</button>
        </div>
      )}
      <div className="dcFilter">
        <strong>
          {filter === "All"
            ? "Source register"
            : filter === "Check"
              ? "Needs checking"
              : filter}{" "}
          · {rows.length}
        </strong>
        <select
          aria-label="Filter sources"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        >
          {[
            "All",
            "Check",
            "New",
            "Sellers",
            "Discussion",
            "Comparisons",
            "Excluded",
          ].map((x) => (
            <option key={x} value={x}>
              {x === "All" ? "All sources" : x === "Check" ? "To check" : x}
            </option>
          ))}
        </select>
      </div>
      {!rows.length && (
        <p className="sub">
          {pages.length
            ? "No pages match this filter."
            : "Start with Find & add sources to build the register."}
        </p>
      )}
      {rows.map((p) => {
        const f = p.finding,
          c = p.check,
          evidenceCheck = c?.digest ? c : p.last_successful_check;
        return (
          <div className="dcRecord" key={p.url}>
            <div className="dcLine">
              <a href={p.url} target="_blank" rel="noreferrer">
                {p.label} <ArrowUpRight />
              </a>
              <span>{f?.kind || "New link"}</span>
            </div>
            {!f && <p className="dcNote">{p.url}</p>}
            {f && (
              <>
                <div className="dcTags">
                  {[
                    f.variants
                      ?.map((v) =>
                        v.blend === "Unknown" ? "Blend unclear" : v.blend,
                      )
                      .join(" / ") || f.match,
                    f.pack && f.pack + (board.supported ? " pods" : " units"),
                    f.price && f.price !== f.one_off_price && f.price,
                    f.availability !== "Unknown" && f.availability,
                    f.one_off === true &&
                      (f.one_off_price
                        ? "One-off " + f.one_off_price
                        : "One-off purchase"),
                    f.one_off === false && "Subscription required",
                  ]
                    .filter(Boolean)
                    .map((t) => (
                      <span key={String(t)}>{t}</span>
                    ))}
                </div>
                <p className="dcNote">{f.note}</p>
              </>
            )}
            {evidenceCheck?.barcodes?.length ? (
              <p className="sub">
                Page barcode · {evidenceCheck.barcodes.join(", ")}
              </p>
            ) : null}
            {!!evidenceCheck?.offers.length && (
              <div className="dcOffers">
                <strong>
                  Product markup · {evidenceCheck.at.slice(0, 10)}
                </strong>
                {evidenceCheck.offers.map((offer, i) => (
                  <div key={i}>
                    {[
                      offer.blend,
                      offer.sku,
                      offer.gtin,
                      offer.price,
                      offer.availability,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </div>
                ))}
              </div>
            )}
            {board.scope_notes[p.url] && (
              <p className="sub">{board.scope_notes[p.url]}</p>
            )}
            {board.cautions[p.url] && (
              <p className="dcCaution">{board.cautions[p.url]}</p>
            )}
            <div className="dcLine">
              <details>
                <summary>
                  {f ? f.reviewer + " · " + f.checked?.slice(0, 10) : p.origin}{" "}
                  {c ? " · " + c.status : " · Evidence details"}
                </summary>
                <p>
                  {p.origin} ·{" "}
                  <a href={p.url} target="_blank" rel="noreferrer">
                    {p.url}
                  </a>
                </p>
                {p.search_query && (
                  <p>
                    {p.discovered.slice(0, 10)} · {p.search_query}
                  </p>
                )}
                {p.via && (
                  <p>
                    Found via{" "}
                    <a href={p.via} target="_blank" rel="noreferrer">
                      {new URL(p.via).hostname}
                    </a>
                  </p>
                )}
                {c && (
                  <p>
                    {new Date(c.at).toLocaleString("en-GB")} · {c.status}
                    <br />
                    {c.signals.join(" · ")}
                    {c.signals.length > 0 &&
                      ". Page-wide signals may refer to different items."}
                  </p>
                )}
              </details>
              <button
                disabled={busy}
                onClick={() => {
                  toggle(p.url);
                  setKind(f?.kind || "Retailer");
                  setMatch(
                    !board.supported && f?.match === "Named blend"
                      ? "Product family"
                      : f?.match || "Product family",
                  );
                  setOneOff(f?.one_off == null ? "" : f.one_off ? "yes" : "no");
                }}
              >
                {panel === p.url ? "Close" : "Review"}
              </button>
            </div>
            {panel === p.url && (
              <form
                className="dcEdit"
                onSubmit={(e) => {
                  e.preventDefault();
                  const fields = new FormData(e.currentTarget);
                  void run("review", {
                    urls: [p.url],
                    evidence: {
                      kind,
                      match,
                      variants: readVariants(fields),
                      pack: Number(fields.get("pack")) || null,
                      availability: fields.get("availability") || "Unknown",
                      one_off:
                        fields.get("one_off") === "yes"
                          ? true
                          : fields.get("one_off") === "no"
                            ? false
                            : null,
                      price: fields.get("price") || "",
                      one_off_price: fields.get("one_off_price") || "",
                      note: fields.get("note"),
                    },
                  });
                }}
              >
                <strong>Verify the page</strong>
                <p>
                  {board.supported
                    ? "Open the original page. Check the market, blend, pack, price basis and actual order control."
                    : "Check the exact variant against the campaign item. For sellers, check the selected SKU and basket target. Keep a family match if they disagree. Record purchase terms, expiry and any non-GBP prices in the note."}{" "}
                  Record what you saw without identifying contributors.
                </p>
                <div className="dcPair">
                  <label>
                    Source
                    <select
                      autoFocus
                      value={kind}
                      onChange={(e) => setKind(e.target.value)}
                    >
                      {[
                        "Brand",
                        "Retailer",
                        "Comparison",
                        "Editorial",
                        "Community",
                      ].map((k) => (
                        <option key={k}>{k}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Product match
                    <select
                      value={match}
                      onChange={(e) => setMatch(e.target.value)}
                    >
                      {[
                        board.supported ? "Named blend" : "Exact variant",
                        "Product family",
                        "Different product",
                      ].map((k) => (
                        <option key={k}>{k}</option>
                      ))}
                    </select>
                  </label>
                  {shop(kind) && match !== "Different product" && (
                    <>
                      <label>
                        Page availability
                        <select
                          name="availability"
                          defaultValue={f?.availability || "Unknown"}
                        >
                          {[
                            "Unknown",
                            "Order option",
                            "Listing only",
                            "Sold out",
                          ].map((k) => (
                            <option key={k}>{k}</option>
                          ))}
                        </select>
                      </label>
                      <label>
                        One-off purchase for these variants
                        <select
                          name="one_off"
                          value={oneOff}
                          onChange={(e) => setOneOff(e.target.value)}
                        >
                          <option value="">Unknown</option>
                          <option value="yes">Available</option>
                          <option value="no">Subscription required</option>
                        </select>
                      </label>
                      <label>
                        One-off price before delivery
                        <input
                          name="one_off_price"
                          disabled={oneOff !== "yes"}
                          placeholder="£4.85"
                          pattern="£[0-9]{1,5}\.[0-9]{2}"
                          defaultValue={f?.one_off_price}
                        />
                      </label>
                      <label>
                        Displayed price (any purchase type)
                        <input
                          name="price"
                          placeholder="£4.85"
                          pattern="£[0-9]{1,5}\.[0-9]{2}"
                          defaultValue={f?.price}
                        />
                      </label>
                    </>
                  )}
                  {match !== "Different product" && (
                    <label>
                      {board.supported ? "Pods per pack" : "Units per pack"}
                      <input
                        type="number"
                        name="pack"
                        min="1"
                        max="10000"
                        defaultValue={f?.pack || ""}
                      />
                    </label>
                  )}
                </div>
                {board.supported &&
                  shop(kind) &&
                  match !== "Different product" && (
                    <VariantInputs
                      named={match === "Named blend"}
                      variants={f?.variants || []}
                    />
                  )}
                <label>
                  Evidence from this check
                  <textarea
                    name="note"
                    minLength={8}
                    maxLength={480}
                    required
                  />
                </label>
                {error && <p role="alert">{error}</p>}
                <button className="primary" disabled={busy}>
                  Save review
                </button>
              </form>
            )}
          </div>
        );
      })}
    </div>
  );
}
