import { useEffect, useState } from "react";
import { BookOpen, Plus, ArrowLeft } from "lucide-react";
import { Procedures } from "./Procedures";
import { post, workspaceFetch } from "../../workspace";

type Product = {
  item: string;
  sku: string;
  facts: string;
  sources: { label: string; url: string }[];
};
type Brand = {
  brand: string;
  market: string;
  profile: string;
  policies: string;
  products: Product[];
};
type Entry = { id: string; version: number; data: Brand };
export type Pin = Omit<Brand, "products"> & {
  id: string;
  version: number;
  product: Product;
  sku: string;
};

const emptyProduct = (): Product => ({
  item: "",
  sku: "",
  facts: "",
  sources: [],
});
const blank = (): Entry => ({
  id: "",
  version: 0,
  data: {
    brand: "",
    market: "",
    profile: "",
    policies: "",
    products: [emptyProduct()],
  },
});

async function library(body?: unknown) {
  const response = await (body
    ? post("/api/knowledge", body)
    : workspaceFetch("/api/knowledge"));
  const result = await response.json();
  if (!response.ok)
    throw Error(
      typeof result.detail === "string"
        ? result.detail
        : result.detail?.[0]?.msg || "Couldn’t load workspace knowledge.",
    );
  return result;
}

export function PinnedKnowledge({ pin }: { pin: Pin }) {
  return (
    <section className="pinnedKnowledge">
      <strong>
        {pin.brand} · {pin.market} · v{pin.version}
      </strong>
      <p>{pin.profile}</p>
      <b>
        {pin.product.item} · {pin.sku}
      </b>
      <p>{pin.product.facts}</p>
      <strong>Commercial policy</strong>
      <p>{pin.policies}</p>
      {!!pin.product.sources.length && (
        <>
          <strong>Approved research sources</strong>
          <p className="sub">Verify each page before using its claims.</p>
          {pin.product.sources.map((s) => (
            <p key={s.url}>
              <a href={s.url} target="_blank" rel="noreferrer">
                {s.label} ↗
              </a>
            </p>
          ))}
        </>
      )}
    </section>
  );
}

function useLibrary() {
  const [entries, setEntries] = useState<Entry[]>();
  const [error, setError] = useState("");
  const [reload, refresh] = useState(0);
  useEffect(() => {
    let active = true;
    setError("");
    setEntries(undefined);
    library()
      .then((data) => {
        if (active) setEntries(data);
      })
      .catch(() => {
        if (active)
          setError("Couldn’t load the knowledge base. Try refreshing.");
      });
    return () => {
      active = false;
    };
  }, [reload]);
  return { entries, error, refresh: () => refresh((n) => n + 1) };
}

export function ProductPicker({
  pin,
  select,
  manage,
  disabled,
}: {
  pin?: Pin;
  select: (pin?: Pin) => void;
  manage: () => void;
  disabled: boolean;
}) {
  const { entries, error, refresh } = useLibrary();
  const [id, choose] = useState(pin?.id || "");
  const current = entries?.find((e) => e.id === id);
  return (
    <div className="knowledgePicker">
      <div className="knowledgeHeading">
        <strong>
          <BookOpen size={16} /> Workspace knowledge
        </strong>
        <button type="button" disabled={disabled} onClick={manage}>
          Manage library
        </button>
      </div>
      {error ? (
        <p role="alert">
          {error}{" "}
          <button type="button" disabled={disabled} onClick={refresh}>
            Refresh
          </button>
        </p>
      ) : !entries ? (
        <p className="sub">Loading profiles…</p>
      ) : entries.length === 0 ? (
        <p className="sub">
          Save a profile once to reuse products, policies and sources in future
          campaigns. You can also use just the brief.
        </p>
      ) : (
        <div className="pair">
          <label>
            Saved brand
            <select
              disabled={disabled}
              value={id}
              onChange={(e) => {
                choose(e.target.value);
                select();
              }}
            >
              <option value="">Use brief only</option>
              {entries.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.data.brand} · {e.data.market} · v{e.version}
                </option>
              ))}
            </select>
          </label>
          {current && (
            <label>
              Catalogue product
              <select
                required
                disabled={disabled}
                value={pin?.sku || ""}
                onChange={(e) => {
                  const { products, ...brand } = current.data;
                  const product = products.find(
                    (p) => p.sku === e.target.value,
                  );
                  select(
                    product
                      ? {
                          ...brand,
                          product,
                          id,
                          version: current.version,
                          sku: product.sku,
                        }
                      : undefined,
                  );
                }}
              >
                <option value="">Choose a product</option>
                {current.data.products.map((p) => (
                  <option key={p.sku} value={p.sku}>
                    {p.item} · {p.sku}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
      )}
      {pin && (
        <>
          <button
            type="button"
            disabled={disabled}
            onClick={() => {
              choose("");
              select();
            }}
          >
            Clear selection
          </button>
          {entries && current?.version !== pin.version && (
            <p role="alert">
              This version changed. Clear the selection and choose again.
            </p>
          )}
          <details>
            <summary>Review selected knowledge</summary>
            <PinnedKnowledge pin={pin} />
          </details>
        </>
      )}
    </div>
  );
}

export function KnowledgeLibrary({ back }: { back: () => void }) {
  const { entries, error, refresh } = useLibrary();
  const [entry, edit] = useState<Entry>();
  const [procedures, manage] = useState<Entry>();
  const [saving, save] = useState(false);
  const [issue, show] = useState("");
  const [message, announce] = useState("");
  async function change(action: "archive" | "revise" | "create") {
    if (!entry || saving) return;
    if (
      action === "archive" &&
      !window.confirm(
        "Archive this brand for future projects? Existing projects retain their approved copy.",
      )
    )
      return;
    save(true);
    show("");
    try {
      const result = await library({
        action,
        approved: true,
        ...(entry.id ? { id: entry.id, expected: entry.version } : {}),
        ...(action === "archive" ? {} : { data: entry.data }),
      });
      announce(
        entry.data.brand +
          (action === "archive"
            ? " archived."
            : " · Version " + result.version + " approved."),
      );
      edit(undefined);
      refresh();
    } catch (e) {
      show(e instanceof Error ? e.message : "Couldn’t save knowledge.");
    } finally {
      save(false);
    }
  }
  if (procedures)
    return <Procedures entry={procedures} back={() => manage(undefined)} />;
  if (!entry)
    return (
      <div className="planner knowledgeEditor">
        <button type="button" onClick={back}>
          <ArrowLeft size={15} /> Back
        </button>
        <h3>Workspace knowledge</h3>
        <p className="sub">
          Choose a brand and market to manage its catalogue. Changes apply to
          future projects. Existing projects keep their approved version.
        </p>
        {message && <p role="status">{message}</p>}
        {error ? (
          <p role="alert">
            {error} <button onClick={refresh}>Refresh</button>
          </p>
        ) : !entries ? (
          <p>Loading profiles…</p>
        ) : (
          entries.map((e) => (
            <div key={e.id}>
              <button
                type="button"
                className="libraryRecord"
                onClick={() => {
                  edit(e);
                  show("");
                }}
              >
                <strong>
                  {e.data.brand} · {e.data.market}
                </strong>
                <span>
                  {e.data.products.length} product
                  {e.data.products.length === 1 ? "" : "s"} · v{e.version}
                </span>
              </button>
              <button type="button" onClick={() => manage(e)}>
                Procedures for {e.data.brand} · {e.data.market}
              </button>
            </div>
          ))
        )}
        <div className="planActions">
          <button
            type="button"
            className="primary"
            onClick={() => {
              edit(blank());
              show("");
            }}
          >
            <Plus size={16} /> Add brand
          </button>
        </div>
      </div>
    );
  const data = entry.data;
  const update = (values: Partial<Brand>) =>
    edit({ ...entry, data: { ...data, ...values } });
  const product = (index: number, values: Partial<Product>) =>
    update({
      products: data.products.map((p, i) =>
        index === i ? { ...p, ...values } : p,
      ),
    });
  return (
    <form
      className="planner knowledgeEditor"
      onSubmit={(e) => {
        e.preventDefault();
        void change(entry.id ? "revise" : "create");
      }}
    >
      <h3>
        {entry.id ? "Revise brand · v" + entry.version : "New brand profile"}
      </h3>
      <p className="sub">
        Only include information approved for use with an analyst. Live chat may
        send the chosen profile, policy and product to your provider. Keep
        credentials and personal data out.
      </p>
      <fieldset disabled={saving}>
        <div className="pair">
          <label>
            Brand name
            <input
              required
              maxLength={140}
              value={data.brand}
              onChange={(e) => update({ brand: e.target.value })}
            />
          </label>
          <label>
            Market
            <input
              required
              maxLength={140}
              value={data.market}
              onChange={(e) => update({ market: e.target.value })}
            />
          </label>
        </div>
        <label>
          Brand profile
          <textarea
            required
            maxLength={2000}
            value={data.profile}
            placeholder="Positioning, audiences and brand guidelines"
            onChange={(e) => update({ profile: e.target.value })}
          />
        </label>
        <label>
          Commercial policy
          <textarea
            required
            maxLength={2000}
            value={data.policies}
            placeholder="Approved claims, pricing rules and exclusions"
            onChange={(e) => update({ policies: e.target.value })}
          />
        </label>
        <h3>Product catalogue</h3>
        {data.products.map((p, i) => (
          <section key={i} className="catalogueEntry">
            <div className="knowledgeHeading">
              <strong>Product {i + 1}</strong>
              {data.products.length > 1 && (
                <button
                  type="button"
                  onClick={() =>
                    update({
                      products: data.products.filter((_, j) => i !== j),
                    })
                  }
                >
                  Remove product
                </button>
              )}
            </div>
            <div className="pair">
              <label>
                Product or variant
                <input
                  required
                  maxLength={140}
                  value={p.item}
                  onChange={(e) => product(i, { item: e.target.value })}
                />
              </label>
              <label>
                Catalogue ID or SKU
                <input
                  required
                  maxLength={140}
                  value={p.sku}
                  onChange={(e) => product(i, { sku: e.target.value })}
                />
              </label>
            </div>
            <label>
              Product facts
              <textarea
                required
                maxLength={2000}
                value={p.facts}
                onChange={(e) => product(i, { facts: e.target.value })}
              />
            </label>
            {p.sources.map((s, j) => (
              <div key={j} className="pair">
                <label>
                  Source label
                  <input
                    required
                    maxLength={140}
                    value={s.label}
                    onChange={(e) =>
                      product(i, {
                        sources: p.sources.map((r, k) =>
                          k === j ? { ...s, label: e.target.value } : r,
                        ),
                      })
                    }
                  />
                </label>
                <label>
                  Public HTTPS page
                  <input
                    type="url"
                    required
                    maxLength={500}
                    value={s.url}
                    onChange={(e) =>
                      product(i, {
                        sources: p.sources.map((r, k) =>
                          k === j ? { ...s, url: e.target.value } : r,
                        ),
                      })
                    }
                  />
                </label>
                <button
                  type="button"
                  onClick={() =>
                    product(i, { sources: p.sources.filter((_, k) => k !== j) })
                  }
                >
                  Remove source
                </button>
              </div>
            ))}
            {p.sources.length < 8 && (
              <button
                type="button"
                onClick={() =>
                  product(i, {
                    sources: [...p.sources, { label: "", url: "" }],
                  })
                }
              >
                + Add research source
              </button>
            )}
          </section>
        ))}
        {data.products.length < 80 && (
          <button
            type="button"
            onClick={() =>
              update({ products: [...data.products, emptyProduct()] })
            }
          >
            + Add another product
          </button>
        )}
      </fieldset>
      <p className="sub">
        Approval makes this version available across your workspace. Sources are
        starting points for research. Saving visits no pages.
      </p>
      {issue && <p role="alert">{issue}</p>}
      <div className="planActions">
        <button
          type="button"
          disabled={saving}
          onClick={() => {
            edit(undefined);
            refresh();
          }}
        >
          Cancel
        </button>
        {entry.id && (
          <button
            type="button"
            disabled={saving}
            onClick={() => void change("archive")}
          >
            Archive brand
          </button>
        )}
        <button type="submit" className="primary" disabled={saving}>
          Approve & save
        </button>
      </div>
    </form>
  );
}
