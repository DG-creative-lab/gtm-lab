import { workspaceFetch } from "../../workspace";
import { useEffect, useState } from "react";
import { RotateCcw } from "lucide-react";
import "./storefront.css";

const blends = ["House", "House Decaf"] as const;
type Blend = (typeof blends)[number];
const histories = [null, ...blends] as const;
const policies = {
  default: "Always House",
  memory: "Saved blend first",
  link: "Link first",
};
type Rule = keyof typeof policies;
const rules = Object.keys(policies) as Rule[];
type Case = {
  arm: "grind" | "variant";
  saved: Blend | null;
  rule: Rule;
  linked: boolean;
  listed: boolean;
  visible: Blend;
  buy: Blend;
  verified: boolean;
};
type Study = {
  browser: string;
  model: {
    product: {
      price: string;
      date: string;
      variants: Record<Blend, { sku: string; id: string }>;
    };
    cases: Case[];
  };
};
const initial = {
  arm: "variant",
  saved: "House",
  rule: "memory",
  linked: true,
  listed: true,
} as const;
type Inputs = Pick<Case, "arm" | "saved" | "rule" | "linked" | "listed">;

function Pod({ decaf }: { decaf: boolean }) {
  return (
    <svg viewBox="0 0 128 110" aria-hidden="true" className="sfPod" fill="none">
      <g transform="rotate(-14 64 55)">
        <path
          d="M14 25H114L94 90Q92 97 80 98H48Q36 97 34 90Z"
          fill={decaf ? "#c99870" : "#efb3b8"}
        />
        <path
          d="M83 34L75 98H84Q93 97 95 87L114 25Z"
          fill="#47291e"
          opacity=".18"
        />
        <path d="M25 31L42 89L49 93L37 31Z" fill="#fff" opacity=".25" />
        <ellipse
          cx="64"
          cy="25"
          rx="58"
          ry="16"
          fill={decaf ? "#ad7858" : "#d59099"}
        />
        <ellipse
          cx="64"
          cy="21"
          rx="58"
          ry="16"
          fill={decaf ? "#f1d2af" : "#ffdadb"}
        />
        <ellipse
          cx="64"
          cy="21"
          rx="48"
          ry="11"
          stroke="#56291e"
          opacity=".4"
        />
        <text
          textAnchor="middle"
          x="63"
          y="71"
          fontSize="24"
          fontFamily="Georgia"
          fontWeight="bold"
          fill="#432519"
        >
          {decaf ? "D" : "H"}
        </text>
      </g>
    </svg>
  );
}

export function Storefront() {
  const [study, setStudy] = useState<Study>();
  const [error, fail] = useState(false);
  const [input, set] = useState<Inputs>(initial);
  useEffect(() => {
    workspaceFetch("/api/storefront-study")
      .then(async (response) => {
        if (!response.ok) throw Error();
        const data = await response.json();
        if (
          data.model.origin !== "simulation" ||
          data.model.version !== "grind-storefront-v1" ||
          data.model.cases.length !== 72
        )
          throw Error();
        setStudy(data);
      })
      .catch(() => fail(true));
  }, []);
  if (!study)
    return (
      <p role="status">
        {error
          ? "Simulation unavailable. Rebuild the local study."
          : "Loading local simulation…"}
      </p>
    );
  const { product, cases } = study.model;
  const { arm, saved, rule, linked, listed } = input;
  const rows = cases.filter(
    (c) => c.arm === arm && c.listed === listed && c.linked === linked,
  );
  const current = rows.find((c) => c.rule === rule && c.saved === saved);
  if (!current || rows.length !== 9)
    return <p role="alert">Incomplete simulation. Rebuild the study.</p>;
  const { visible, buy, verified } = current;
  const reason =
    rule === "default"
      ? "The default overrides both the link and any saved preference."
      : rule === "memory" && saved
        ? "The saved blend takes priority over the incoming link."
        : arm === "variant"
          ? "The explicit variant selects House Decaf."
          : saved
            ? "The shared link leaves the saved blend in place."
            : "With no explicit variant or saved blend, the page falls back to House.";
  return (
    <section className="evaluation retailStudy competition sf">
      <div className="evalMeta">
        <span>GRIND / UK · LOCAL SIMULATION</span>
        <button onClick={() => set(initial)}>
          <RotateCcw />
          Reset
        </button>
      </div>
      <h1>What opens from a Decaf recommendation?</h1>
      <p>
        Change the link, saved preference or selection rule. Each combination
        replays a local browser check. No visits go to Grind.
      </p>
      <div className="sfGrid">
        <div className="sfSettings">
          <fieldset>
            <legend>Recommendation link</legend>
            <div>
              {(["grind", "variant"] as const).map((a) => (
                <button
                  key={a}
                  aria-pressed={arm === a}
                  onClick={() => set({ ...input, arm: a })}
                >
                  {a === "variant" ? "Decaf link" : "Shared link"}
                </button>
              ))}
            </div>
          </fieldset>
          <fieldset>
            <legend>Saved blend</legend>
            <div>
              {histories.map((b) => (
                <button
                  key={b ?? "fresh"}
                  aria-pressed={saved === b}
                  onClick={() => set({ ...input, saved: b })}
                >
                  {b ?? "None"}
                </button>
              ))}
            </div>
          </fieldset>
          <label>
            Selection rule
            <select
              value={rule}
              onChange={(e) => set({ ...input, rule: e.target.value as Rule })}
            >
              {rules.map((r) => (
                <option key={r} value={r}>
                  {policies[r]}
                </option>
              ))}
            </select>
          </label>
          <details>
            <summary>Product data</summary>
            <label>
              <input
                type="checkbox"
                checked={linked}
                onChange={() => set({ ...input, linked: !linked })}
              />
              HTML buy link follows the incoming link
            </label>
            <label>
              <input
                type="checkbox"
                checked={listed}
                onChange={() => set({ ...input, listed: !listed })}
              />
              Include the Decaf offer in JSON-LD
            </label>
            <p className="sub">
              Turning off the first option fixes the buy target to House. These
              two fields work independently of the blend control.
            </p>
          </details>
        </div>
        <div className="sfPreview" aria-live="polite">
          <div className="sfProduct">
            <Pod decaf={visible === "House Decaf"} />
            <div>
              <small>DISPLAYED BLEND</small>
              <strong>{visible}</strong>
              <span>10 pods · £{product.price}</span>
            </div>
          </div>
          <p>{reason}</p>
          <dl>
            <div>
              <dt>HTML buy target</dt>
              <dd>
                {buy} <small>{product.variants[buy].sku}</small>
              </dd>
            </div>
            <div>
              <dt>Decaf offer</dt>
              <dd>{verified ? "Verified in markup" : "Missing in markup"}</dd>
            </div>
          </dl>
          <strong className="sfNote">
            {visible !== buy
              ? "Displayed blend and buy target differ"
              : visible !== "House Decaf"
                ? "The recommendation leads to regular House"
                : verified
                  ? "All three signals agree on Decaf"
                  : "Decaf is visible without a structured offer"}
          </strong>
        </div>
      </div>
      <h3>Which rule changes the outcome?</h3>
      <p className="sub">
        Each cell shows the displayed blend for the{" "}
        {arm === "grind" ? "shared" : "Decaf"} link. Select a cell to replay
        that combination above.
      </p>
      <div className="ciTable">
        <table>
          <thead>
            <tr>
              <th>Selection rule</th>
              <th>Fresh visit</th>
              <th>House saved</th>
              <th>Decaf saved</th>
            </tr>
          </thead>
          <tbody>
            {rules.map((r) => (
              <tr key={r}>
                <th scope="row">{policies[r]}</th>
                {histories.map((b) => {
                  const row = rows.find((c) => c.rule === r && c.saved === b);
                  return (
                    <td key={b ?? "fresh"}>
                      <button
                        aria-pressed={rule === r && saved === b}
                        aria-label={
                          policies[r] +
                          ", " +
                          (b ? b + " saved" : "fresh visit") +
                          ", shows " +
                          row?.visible
                        }
                        disabled={!row}
                        onClick={() => set({ ...input, rule: r, saved: b })}
                      >
                        {row?.visible === "House Decaf"
                          ? "Decaf"
                          : (row?.visible ?? "Unknown")}
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h3>What would distinguish the explanations?</h3>
      <p>
        In a merchant-approved test, compare a fresh Decaf link with the same
        link after saving House. If only the second visit shows House,
        investigate whether saved preferences override explicit links.
      </p>
      <p className="sub">
        72 synthetic conditions · Chromium {study.browser} · Two blends from the{" "}
        {product.date} reference. Saved choices are seeded. The rules are
        assumptions. These checks cannot establish real shopper frequency, AI
        ranking or purchases.
      </p>
    </section>
  );
}
