import { useState } from "react";
import {
  ArrowLeft,
  ArrowUpRight,
  CircleCheck,
  CircleHelp,
  GitCompareArrows,
  TriangleAlert,
} from "lucide-react";
import { post } from "../../workspace";

export type Variant = { blend: string; sku: string; gtin: string };
type Listing = Variant & {
  id: string;
  label: string;
  url: string;
  pack: number | null;
  price: string;
  availability: string;
  note: string;
  checked: string;
  reviewer: string;
  observed: string[];
  base_gtin?: string;
};
type Comparison = {
  state: "match" | "unresolved" | "different" | "conflict";
  title: string;
  reason: string;
  action: string;
  left: Listing;
  right: Listing;
};
export type Identity = { items: Listing[]; comparison: Comparison | null };
function label(r: Listing) {
  return [
    r.label,
    r.blend === "Unknown" ? "Blend unclear" : r.blend,
    r.pack && r.pack + " pods",
  ]
    .filter(Boolean)
    .join(" · ");
}

export function Products({
  identity,
  id,
  revision,
  back,
  review,
}: {
  identity: Identity;
  id: string;
  revision: string;
  back: () => void;
  review: (url: string) => void;
}) {
  const [pair, setPair] = useState(identity.comparison);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const items = identity.items;
  async function choose(left: string, right: string) {
    setError("");
    setBusy(true);
    try {
      const res = await post("/api/projects/" + id + "/discovery/compare", {
        left,
        right,
        revision,
      });
      const data = await res.json();
      if (!res.ok)
        throw Error(
          typeof data.detail === "string"
            ? data.detail
            : "Reload the source register.",
        );
      setPair(data);
    } catch (e) {
      setError(
        e instanceof Error
          ? e.message
          : "Could not compare the selected listings.",
      );
    } finally {
      setBusy(false);
    }
  }
  const Icon =
    pair?.state === "match"
      ? CircleCheck
      : pair?.state === "different"
        ? GitCompareArrows
        : pair?.state === "conflict"
          ? TriangleAlert
          : CircleHelp;
  return (
    <div className="products">
      <button className="backSources" onClick={back}>
        <ArrowLeft />
        Digital coverage
      </button>
      <h1>Product matching</h1>
      <p className="sub">Grind decaf pods · UK</p>
      {!pair ? (
        <p>
          Review two seller listings or product variants in Digital coverage to
          start comparing.
        </p>
      ) : (
        <>
          <div className="productPickers">
            {(["left", "right"] as const).map((side, i) => (
              <label key={side}>
                {i ? "Second listing" : "First listing"}
                <select
                  disabled={busy}
                  value={pair[side].id}
                  onChange={(e) =>
                    choose(
                      i ? pair.left.id : e.target.value,
                      i ? e.target.value : pair.right.id,
                    )
                  }
                >
                  {items.map((item) => (
                    <option
                      key={item.id}
                      value={item.id}
                      disabled={item.id === (i ? pair.left.id : pair.right.id)}
                    >
                      {label(item)}
                    </option>
                  ))}
                </select>
              </label>
            ))}
          </div>
          {error && <p role="alert">{error}</p>}
          <div className={"productVerdict " + pair.state} role="status">
            <Icon />
            <div>
              <strong>{pair.title}</strong>
              <p>{pair.reason}</p>
              <p>{pair.action}</p>
            </div>
          </div>
          <div className="productFacts">
            {[pair.left, pair.right].map((r) => (
              <div className="productSide" key={r.id}>
                <a href={r.url} target="_blank" rel="noreferrer">
                  {r.label}
                  <ArrowUpRight />
                </a>
                <dl>
                  <dt>Blend</dt>
                  <dd>{r.blend === "Unknown" ? "Unconfirmed" : r.blend}</dd>
                  <dt>Pack size</dt>
                  <dd>{r.pack ? r.pack + " pods" : "Unknown"}</dd>
                  <dt>GTIN</dt>
                  <dd className={r.gtin ? "code" : "missing"}>
                    {r.gtin || "Missing"}
                  </dd>
                  {r.base_gtin && r.base_gtin !== r.gtin && (
                    <>
                      <dt>Reviewed base page GTIN</dt>
                      <dd className="code">{r.base_gtin}</dd>
                    </>
                  )}
                  {r.observed.length > 0 && (
                    <>
                      <dt>Page data</dt>
                      <dd className="code">{r.observed.join(", ")}</dd>
                    </>
                  )}
                  <dt>Seller SKU</dt>
                  <dd>{r.sku || "—"}</dd>
                  <dt>Offer</dt>
                  <dd>
                    {r.price || "—"} · {r.availability}
                  </dd>
                </dl>
                <small>
                  {r.reviewer} · {r.checked.slice(0, 10)}
                </small>
                <p>{r.note}</p>
                <button onClick={() => review(r.url)}>
                  Review listing <ArrowUpRight />
                </button>
              </div>
            ))}
          </div>
          <details>
            <summary>How matching works</summary>
            <p>
              Each blend and pack size gets its own record. A shared, reviewed
              barcode (GTIN) with matching pack counts can establish identity.
              Inconsistent evidence triggers a manual check. A valid check digit
              only verifies the number’s format.
            </p>
            <p>
              Seller codes, price, stock, coffee intensity and similar
              descriptions cannot confirm identity. This comparison keeps all
              offers and original reviews intact.
            </p>
          </details>
        </>
      )}
    </div>
  );
}

export function VariantInputs({
  named,
  variants,
}: {
  named: boolean;
  variants: Variant[];
}) {
  const [blend, setBlend] = useState(
    variants.length === 2
      ? "Both blends"
      : variants[0]?.blend === "Unknown"
        ? ""
        : variants[0]?.blend || "",
  );
  const selected = named
    ? blend === "Both blends"
      ? ["House decaf", "Dark decaf"]
      : blend
        ? [blend]
        : []
    : ["Unknown"];
  return (
    <div className="variantInputs">
      {named && (
        <label>
          Confirmed blend
          <select
            value={blend}
            onChange={(e) => setBlend(e.target.value)}
            required
          >
            <option value="">Choose the labelled blend</option>
            <option>House decaf</option>
            <option>Dark decaf</option>
            <option>Both blends</option>
          </select>
        </label>
      )}
      {selected.map((k) => {
        const item = variants.find((v) => v.blend === k);
        return (
          <div className="dcPair" key={k}>
            <input type="hidden" name="blend" value={k} />
            <label>
              {k === "Unknown" ? "GTIN" : k + " GTIN"}
              <input
                inputMode="numeric"
                name="gtin"
                placeholder="Optional barcode"
                maxLength={14}
                defaultValue={item?.gtin}
              />
            </label>
            <label>
              Seller SKU
              <input
                name="sku"
                maxLength={48}
                placeholder="Optional seller code"
                defaultValue={item?.sku}
              />
            </label>
          </div>
        );
      })}
      <p>
        Enter a barcode only when the seller or packaging confirms it for this
        exact variant. Leave unknown identifiers blank.
      </p>
    </div>
  );
}

export function readVariants(data: FormData) {
  return data.getAll("blend").map((blend, i) => ({
    blend,
    sku: data.getAll("sku")[i],
    gtin: data.getAll("gtin")[i],
  }));
}
