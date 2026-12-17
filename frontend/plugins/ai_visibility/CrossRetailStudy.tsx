import { useState, useEffect } from "react";

type Offer = {
  id: string;
  name: string;
  url: string;
  shop: string;
  state: string;
  identity: string | null;
  gtin: string;
  pence: number | null;
  issues: string[];
  home: boolean | null;
};
type Study = {
  sources: {
    shop: string;
    label: string;
    url: string;
    seen: number;
    plausible: number;
    inspected: number;
    verified: number;
    error: string | null;
  }[];
  offers: Offer[];
  verified: number;
  groups: number;
  inspected: number;
  plausible: number;
  confidence: {
    unread: number;
    held: number;
    corroborated: number;
    retained: Record<string, number>;
    pairs: { left: string; right: string; reason: string }[];
  };
  reference: { name: string; state: string }[];
  matched: number;
  found: number;
  controls_seen: number;
  controls_admitted: number;
  unlabelled: number;
  calls: number;
  date: string;
  model: string;
  seconds: number;
};

export function CrossRetailStudy() {
  const [data, set] = useState<Study>(),
    [error, fail] = useState(false);
  const [omit, exclude] = useState(""),
    [state, filter] = useState("Held");
  useEffect(() => {
    fetch("/cross-retail.json")
      .then((r) => r.json())
      .then(set)
      .catch(() => fail(true));
  }, []);
  if (!data)
    return (
      <p role="status">
        {error ? "Couldn’t load the retail study." : "Loading the study…"}
      </p>
    );
  const { confidence: c, offers, sources } = data;
  const retailer = (shop: string) =>
    sources.find((s) => s.shop === shop)!.label;
  const byId = (id: string) => offers.find((o) => o.id === id)!;
  const matches = offers.filter(
    (o) => o.shop !== omit && o.state === "Verified",
  );
  const remaining = omit ? c.retained[omit] : data.groups;
  const home = matches.filter((o) => o.home);
  function listing(o: Offer) {
    return (
      <div className="retailRow" key={o.id}>
        <div>
          <a href={o.url} target="_blank" rel="noreferrer">
            {o.name}
          </a>
          <small>
            {retailer(o.shop)}
            {o.home ? " · Home compostable claim" : ""}
            {o.issues.length ? " · " + o.issues.join(", ") : ""}
            {o.identity ? " · " + o.identity : ""}
            {o.gtin ? " · GTIN " + o.gtin : ""}
          </small>
        </div>
        <strong>
          {o.pence && !o.issues.includes("Price conflict")
            ? "£" + (o.pence / 100).toFixed(2)
            : "—"}
        </strong>
      </div>
    );
  }
  return (
    <section className="evaluation retailStudy">
      <div className="evalMeta">
        <span>GRIND / UK · LIVE STUDY</span>
        <span>
          {data.date} · {data.model}
        </span>
      </div>
      <h1>How much does the shortlist depend on one retailer?</h1>
      <p>
        The agent verified {data.verified} competing offers for Grind Decaf Eco
        Pods. Five came from MaxiCoffee UK. Each needed to be a single decaf
        ten-pack under £6 before delivery, with explicit Nespresso Original
        compatibility.
      </p>
      <div className="evalTotals">
        {[
          [data.inspected + " / " + data.plausible, "Candidates checked"],
          [data.verified, "Verified offers"],
          [c.held, "Held for review"],
          [c.corroborated, "Matched across retailers"],
        ].map(([n, l]) => (
          <div key={l}>
            <b>{n}</b>
            <small>{l}</small>
          </div>
        ))}
      </div>
      <h3>Where the agent looked</h3>
      <div className="retailFunnel">
        {sources.map((s) => (
          <div key={s.shop}>
            <header>
              <a href={s.url} target="_blank" rel="noreferrer">
                {s.label} ↗
              </a>
              <span>
                {s.error ||
                  [
                    s.seen + " results",
                    s.plausible + " plausible",
                    s.inspected + " checked",
                    s.verified + " verified",
                  ].join(" · ")}
              </span>
            </header>
            <div aria-hidden="true" className="retailTrack">
              <div
                style={{
                  width: (100 * s.inspected) / Math.max(1, s.plausible) + "%",
                }}
              >
                <div
                  style={{
                    width: (100 * s.verified) / Math.max(1, s.inspected) + "%",
                  }}
                />
              </div>
            </div>
          </div>
        ))}
        <p className="sub">
          Each bar covers one retailer’s plausible listings. The darkest segment
          shows verified offers. {c.unread} listings remain unread. The sample
          cannot establish UK market coverage.
        </p>
      </div>
      <h3>Remove a retailer</h3>
      <p className="sub">
        This replay keeps the agent’s inspections fixed. It spends no additional
        budget.
      </p>
      <div className="filters" role="group" aria-label="Exclude one retailer">
        {[{ shop: "", label: "All retailers" }, ...sources].map((s) => (
          <button
            key={s.shop}
            aria-pressed={omit === s.shop}
            onClick={() => exclude(s.shop)}
          >
            {s.shop ? "Without " : ""}
            {s.label}
          </button>
        ))}
      </div>
      <div role="status" className="stress">
        <b>
          {remaining} of {data.groups} product groups remain
        </b>{" "}
        · {home.length} with a recorded home compostability claim
      </div>
      {matches.map(listing)}
      <p className="sub">
        Prices and claims reflect retailer pages on the study date. Delivery and
        checkout were outside the test. Missing claims remain unknown.
      </p>
      <h3>Outstanding checks across all retailers</h3>
      <div className="filters" role="group" aria-label="Review listings">
        {["Held", "Uninspected", "Read failed", "Not selected"].map((k) => {
          const count = offers.filter((o) => o.state === k).length;
          return (
            count > 0 && (
              <button
                key={k}
                aria-pressed={state === k}
                onClick={() => filter(k)}
              >
                {k} · {count}
              </button>
            )
          );
        })}
      </div>
      {offers.filter((o) => o.state === state).map(listing)}
      <details>
        <summary>Why did similar listings stay separate?</summary>
        <p>
          Only compatible product records with one matching barcode can
          corroborate a product across retailers. Similar brand names flag pairs
          for review.
        </p>
        {c.pairs.map((p) => (
          <div key={p.left + p.right}>
            <h4>{p.reason}</h4>
            {listing(byId(p.left))}
            {listing(byId(p.right))}
          </div>
        ))}
      </details>
      <details>
        <summary>How did the agent perform against known offers?</summary>
        <p>
          The agent surfaced {data.found} of {data.reference.length} preselected
          offers and verified {data.matched}. It admitted{" "}
          {data.controls_admitted} of {data.controls_seen} negative controls.
          The {data.unlabelled} other verified offers were outside this
          benchmark.
        </p>
        {data.reference.map((r) => (
          <div key={r.name} className="retailRow">
            <span>{r.name}</span>
            <strong>{r.state}</strong>
          </div>
        ))}
        <p className="sub">
          These controls were withheld from the agent. They cover a selected
          sample, so overall precision and recall remain unknown.
        </p>
      </details>
      <p className="sub">
        {data.calls} model requests · {sources.length} discovery reads ·{" "}
        {data.inspected} product checks · {data.seconds}s
      </p>
    </section>
  );
}
