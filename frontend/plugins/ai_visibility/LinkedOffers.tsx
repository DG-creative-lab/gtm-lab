import { ArrowUpRight } from "lucide-react";
import type { Board, Finding } from "./Discovery";
import type { Match } from "./Responses";

export type Feedback = {
  current: Record<string, NonNullable<Match["result"]>[]>;
  links: {
    url: string;
    page_url: string;
    label: string;
    stage: string;
    can_check: boolean;
    proposal: Finding | null;
    uses: {
      slot: string;
      index: number;
      surface: string;
      rank: number | null;
      role: string;
      before: string;
      after: string;
      observed: string;
      catalogue: string;
    }[];
  }[];
};

export function LinkedOffers({
  board,
  run,
  open,
  busy,
}: {
  board: Board;
  run: (action: string, body: object) => void;
  open: (slot: string) => void;
  busy: boolean;
}) {
  const links = board.feedback.links;
  if (!links.length) return null;
  return (
    <section className="linkedOffers">
      <h2>From AI responses</h2>
      <p className="sub">
        Reviewed answers can reveal new product pages. Check a source, review
        its variants and compare the matches. Original answers and rankings stay
        locked.
      </p>
      {links.map((link) => {
        const { url, page_url, label, stage, uses, can_check, proposal } = link;
        const page = board.pages.find((p) => p.url === page_url);
        const check = page?.check;
        const evidenceCheck = check?.digest
          ? check
          : page?.last_successful_check;
        const finding = page?.finding;
        const evidence = finding || proposal;
        const slots = [...new Set(uses.map((u) => u.slot))];
        return (
          <article key={url}>
            <div className="linkHeader">
              <a target="_blank" rel="noreferrer" href={url}>
                {label} <ArrowUpRight />
              </a>
              <span>{stage}</span>
            </div>
            <small>{url}</small>
            {check && (
              <p>
                {check.status} · {check.at.slice(0, 10)}
                <br />
                {check.signals.join(" · ")}
                {page?.last_successful_check && (
                  <>
                    Last successful check ·{" "}
                    {page.last_successful_check.at.slice(0, 10)}
                  </>
                )}
              </p>
            )}
            {evidence && (
              <>
                <div className="variantList">
                  {evidence.variants?.map((v) => {
                    const offer = evidenceCheck?.offers.find(
                      (o) => o.sku === v.sku && o.blend === v.blend,
                    );
                    return (
                      <div key={v.blend}>
                        <strong>{v.blend}</strong>
                        <span>
                          {evidence.pack || "?"} pods ·{" "}
                          {evidence.price || "Price unknown"}
                        </span>
                        {v.sku && <code>{v.sku}</code>}
                        {offer?.selector && (
                          <a
                            href={page_url + "?variant=" + offer.selector}
                            target="_blank"
                            rel="noreferrer"
                          >
                            View variant ↗
                          </a>
                        )}
                      </div>
                    );
                  })}
                </div>
                <p>{evidence.note}</p>
                {finding && finding.one_off != null && (
                  <p>
                    {finding.one_off
                      ? finding.one_off_price
                        ? "One-off " + finding.one_off_price
                        : "One-off price unreviewed"
                      : "Subscription required"}
                  </p>
                )}
              </>
            )}
            {!evidence &&
              check?.offers.map((o, i) => (
                <p key={i}>
                  {[o.blend, o.sku, o.price, o.availability]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              ))}
            <div className="matchGrid">
              <small>Answer</small>
              <small>At capture</small>
              <small>Current</small>
              {uses.map((u) => (
                <div key={u.slot + ":" + u.index}>
                  <span>
                    {u.surface} · {u.rank ? "#" + u.rank : u.role}
                  </span>
                  <span>{u.before}</span>
                  <b>
                    {u.after}
                    {board.feedback.current[u.slot]?.[u.index]?.candidates
                      .length === 1 && (
                      <small style={{ display: "block" }}>
                        {
                          board.feedback.current[u.slot][u.index].candidates[0]
                            .blend
                        }
                      </small>
                    )}
                  </b>
                </div>
              ))}
            </div>
            {stage === "Manual review" && (
              <p>
                Review the source manually in the register below. The available
                evidence is insufficient for a proposed offer.
              </p>
            )}
            <div className="offerActions">
              {stage !== "Excluded" && (can_check || !page) && (
                <button
                  className={proposal ? "" : "primary"}
                  disabled={busy}
                  onClick={() => run("check_response", { urls: [url] })}
                >
                  {can_check
                    ? page
                      ? "Recheck page"
                      : "Check product page"
                    : "Add for manual review"}
                </button>
              )}
              {proposal && (
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => run("confirm_offer", { urls: [url] })}
                >
                  Approve variants and rematch
                </button>
              )}
              {slots.map((slot) => (
                <button key={slot} disabled={busy} onClick={() => open(slot)}>
                  View answer
                  {slots.length > 1
                    ? " · " + slot.replace("field:", "")
                    : ""}{" "}
                  <ArrowUpRight />
                </button>
              ))}
            </div>
          </article>
        );
      })}
    </section>
  );
}
