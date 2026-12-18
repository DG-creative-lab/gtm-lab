import { useState } from "react";
import { MessageSquareText } from "lucide-react";
import { post } from "../../workspace";
import "./reassessment.css";

type Arm = "baseline" | "variant";
type Summary = {
  surface: string;
  arm: Arm;
  n: number;
  before: number;
  now: number;
  added: number;
  lost: number;
  direct: number;
  shared: number;
  top: number;
  ranked: number;
  picks: number;
  verified: number;
};
export type ReassessmentData = {
  revision: string;
  baseline: string;
  variant: string;
  advice: string;
  limits: string;
  harms: string[];
  excluded: number;
  summary: Summary[];
  omitted: number;
  lines: {
    slot: string;
    surface: string;
    rank: number | null;
    pick: boolean;
    before: string;
    after: string;
    route: string;
    blend: string;
    flags: string[];
    captured: string;
    url: string;
  }[];
  sources: {
    url: string;
    stage: string;
    slots: string[];
    checked: string;
    status: string;
    digest: string;
    variants: {
      blend: string;
      sku: string;
      pack: number | null;
      price: string;
      url: string;
    }[];
  }[];
  ideas: {
    kind: string;
    title: string;
    slots: string[];
    hypothesis: string;
    rival: string;
    design: string;
    metric: string;
    stop: string;
    control?: string;
    variant?: string;
  }[];
};

export function Reassessment({
  data: d,
  project,
  refresh,
  ask,
  open,
  busy = false,
}: {
  data: ReassessmentData;
  project?: string;
  refresh?: () => Promise<void>;
  ask?: () => void;
  open?: (id: string) => void;
  busy?: boolean;
}) {
  const [saving, setSaving] = useState("");
  const [error, setError] = useState("");
  const [arm, setArm] = useState<Arm>("variant");
  const flags = d.lines.filter((x) => x.flags.length);
  async function update(url: string, action: string) {
    if (!project || !refresh || saving || busy) return;
    setSaving(url);
    setError("");
    try {
      const res = await post("/api/projects/" + project + "/discovery", {
        action,
        revision: d.revision,
        urls: [url],
      });
      if (!res.ok) {
        const body = await res.json();
        throw Error(
          typeof body.detail === "string"
            ? body.detail
            : "Reload the study before reviewing this page.",
        );
      }
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to save the review.");
    } finally {
      setSaving("");
    }
  }
  function slot(id: string) {
    return open ? (
      <button
        type="button"
        className="raSlot"
        key={id}
        onClick={() => open(id)}
      >
        {id}
      </button>
    ) : (
      <span key={id}>{id} </span>
    );
  }
  return (
    <section className="rp ra" aria-label="Catalogue reassessment">
      <small>
        Catalogue revision · {d.revision.slice(0, 10)}{" "}
        {project ? "" : "· saved assessment"}
      </small>
      <h2>Which recommendations match a listing?</h2>
      <p>{d.advice}</p>
      {d.excluded > 0 && (
        <p>
          {d.excluded} pending or excluded platform rounds stay outside this
          comparison.
        </p>
      )}
      {d.sources.map((s) => {
        const ready = s.stage === "Ready for review";
        return (
          <div className="raSource" key={s.url}>
            <strong>
              {s.stage} · {s.slots.length} linked answers
            </strong>
            <a href={s.url} target="_blank" rel="noreferrer">
              {s.url} ↗
            </a>
            {s.checked && (
              <small title={s.digest}>
                {s.status} · {s.checked.slice(0, 10)} · source{" "}
                {s.digest.slice(0, 10)}
              </small>
            )}
            {s.variants.map((v) => (
              <div className="raVariant" key={v.blend}>
                <b>{v.blend}</b>
                <span>
                  {v.pack ?? "?"} pods · {v.price || "Price unknown"}
                </span>
                {v.url ? (
                  <a target="_blank" rel="noreferrer" href={v.url}>
                    {v.sku} ↗
                  </a>
                ) : (
                  <span>{v.sku}</span>
                )}
              </div>
            ))}
            {ready && (
              <p>
                Check the merchant SKU, pack and price before adding to this
                project. Stock on arrival remains unverified.
              </p>
            )}
            {project &&
              refresh &&
              ["New destination", "Manual review", "Ready for review"].includes(
                s.stage,
              ) && (
                <button
                  className="ldPrimary"
                  disabled={busy || !!saving}
                  onClick={() =>
                    update(s.url, ready ? "confirm_offer" : "check_response")
                  }
                >
                  {saving === s.url
                    ? "Updating…"
                    : ready
                      ? "Add reviewed variants and reassess"
                      : "Check public product page"}
                </button>
              )}
          </div>
        );
      })}
      {error && <p role="alert">{error}</p>}
      <label>
        Shopper question{" "}
        <select value={arm} onChange={(e) => setArm(e.target.value as Arm)}>
          <option value="baseline">{d.baseline}</option>
          <option value="variant">{d.variant}</option>
        </select>
      </label>
      <div className="raRows">
        {d.summary
          .filter((r) => r.arm === arm)
          .map((r) => (
            <div key={r.surface}>
              <strong>{r.surface}</strong>
              {r.n ? (
                <>
                  <b>
                    {r.before}/{r.n} → {r.now}/{r.n}
                  </b>
                  <small>Listing matches at capture → now</small>
                  <small>
                    {r.direct} variant links · {r.shared} shared pages
                  </small>
                  <small>
                    {r.ranked
                      ? r.top + "/" + r.ranked + " top three"
                      : "Rank unresolved"}{" "}
                    · {r.picks} first picks · {r.verified} offers still verified
                  </small>
                  {r.lost > 0 && (
                    <small>{r.lost} previous matches need review</small>
                  )}
                </>
              ) : (
                <p>No eligible pairs</p>
              )}
            </div>
          ))}
      </div>
      <small>
        Each answer counts once per measure. One answer can contain several
        links. {d.limits}
      </small>
      {flags.length > 0 && (
        <details>
          <summary>Evidence to check · {flags.length} cards</summary>
          {flags.map((x, i) => (
            <p key={i}>
              {slot(x.slot)} {x.surface} · {x.flags.join(" · ")}
            </p>
          ))}
        </details>
      )}
      {d.lines.length > 0 && (
        <details>
          <summary>Match history · both questions</summary>
          {d.lines.map((x, i) => (
            <div key={i} className="raHistory">
              <span>
                {slot(x.slot)} {x.surface} ·{" "}
                {x.rank ? "#" + x.rank : "Unranked"} {x.pick ? "· Pick" : ""}
              </span>
              <strong title={"Captured under " + x.captured}>
                {x.before} → {x.after}
              </strong>
              <span>
                {x.blend}{" "}
                {x.url ? (
                  <a href={x.url} target="_blank" rel="noreferrer">
                    {x.route} ↗
                  </a>
                ) : (
                  x.route
                )}
              </span>
            </div>
          ))}
        </details>
      )}
      {!!d.omitted && (
        <small>
          {d.omitted} additional rows on AI platforms. Totals use every eligible
          answer.
        </small>
      )}
      {d.ideas.length > 0 && (
        <>
          <h3>What to test next</h3>
          {d.ideas.map((t, i) => (
            <details key={t.title}>
              <summary>
                {i + 1}. {t.title}
              </summary>
              <p>{t.hypothesis}</p>
              <p>
                <b>Alternative explanation</b> · {t.rival}
              </p>
              <p>
                <b>Test</b> · {t.design}
              </p>
              {t.control && t.variant && (
                <p>
                  <a href={t.control} target="_blank" rel="noreferrer">
                    Shared page ↗
                  </a>{" "}
                  ·{" "}
                  <a href={t.variant} target="_blank" rel="noreferrer">
                    Variant ↗
                  </a>
                </p>
              )}
              <p>
                <b>Measure</b> · {t.metric}
              </p>
              <p>{t.stop}</p>
              <small>Evidence · {t.slots.map(slot)}</small>
            </details>
          ))}
        </>
      )}
      {ask && (
        <button className="ldText" disabled={busy || !!saving} onClick={ask}>
          <MessageSquareText size={16} /> Ask about these matches
        </button>
      )}
    </section>
  );
}
