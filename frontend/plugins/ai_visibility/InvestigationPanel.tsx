type Check = {
  source: string;
  role: "first" | "alternative" | "target" | "other";
  quote: string;
  finding: string;
};
type Page = {
  id: string;
  original: boolean;
  time: string;
  url: string;
  title?: string;
  excerpt?: string;
  status: "read" | "unresolved";
  offer?: { price: string; currency: string; availability: string } | null;
};
export type Investigation = {
  id: string;
  time: string;
  model: string;
  status: "running" | "complete" | "failed";
  notes?: string[];
  pages?: Page[];
  query?: string;
  analysis?: {
    first: string;
    answer_quote: string;
    explanation: string;
    gap: string;
    checks: Check[];
    alternative: string;
    hypothesis: string;
    metric: string;
    test: string;
    falsifier: string;
  };
};

function Listing({ page, check }: { page: Page; check?: Check }) {
  const offer = page.offer;
  return (
    <article>
      <div className="sub">
        {page.id} · {page.original ? "Original citation" : "Follow-up search"} ·{" "}
        {new Date(page.time).toLocaleString()}
      </div>
      <a href={page.url} target="_blank" rel="noreferrer">
        {page.title || new URL(page.url).hostname} ↗
      </a>
      <p>
        {page.status === "unresolved"
          ? "Couldn’t verify this page"
          : offer
            ? "Structured offer · " +
              offer.currency +
              " " +
              offer.price +
              " · " +
              offer.availability.replace(/([a-z])([A-Z])/g, "$1 $2")
            : "Page read · No unambiguous structured offer"}
      </p>
      {check && (
        <>
          <p>{check.finding}</p>
          <blockquote>“{check.quote}”</blockquote>
        </>
      )}
      {page.excerpt && (
        <details>
          <summary>Inspect extracted text</summary>
          <p>{page.excerpt}</p>
        </details>
      )}
    </article>
  );
}

export function InvestigationPanel({
  report,
  connected,
  busy,
  run,
  connect,
  refresh,
  brand,
  item,
  market,
}: {
  report?: Investigation;
  connected: boolean;
  busy: boolean;
  run: () => void;
  connect: () => void;
  refresh: () => Promise<void>;
  brand: string;
  item: string;
  market: string;
}) {
  const a = report?.analysis;
  const pages = report?.pages || [];
  const pending =
    report?.status === "running" &&
    Date.now() - Date.parse(report.time) < 300000;
  const order = ["first", "target", "alternative", "other"];
  function rank(page: Page) {
    return order.indexOf(
      a?.checks.find((c) => c.source === page.id)?.role || "other",
    );
  }
  return (
    <section className="offerInvestigation" aria-label="Offer investigation">
      <h3>Offer investigation</h3>
      {report && (
        <p className="sub">
          {report.model} · {new Date(report.time).toLocaleString()} ·{" "}
          {report.status}
        </p>
      )}
      {a && (
        <>
          <h3>
            {a.first ? "First choice · " + a.first : "No explicit first choice"}
          </h3>
          {a.answer_quote && <blockquote>“{a.answer_quote}”</blockquote>}
          <p>{a.explanation}</p>
          <p>{a.gap}</p>
          <p className="sub">
            One recorded answer can explain a stated preference. The ranking
            mechanism and original candidate set remain unknown.
          </p>
        </>
      )}
      {report?.notes?.map((note) => (
        <p key={note} role="status">
          {note}
        </p>
      ))}
      {!!pages.length && (
        <>
          <h3>
            Listing checks · {pages.filter((p) => p.status === "read").length}{" "}
            of {pages.length} pages read
          </h3>
          <p className="sub">
            Prices and availability are snapshots. Later discoveries can’t
            establish what appeared in the original search.
          </p>
          <details>
            <summary>Follow-up question</summary>
            <p>{report?.query}</p>
          </details>
          {[...pages]
            .sort((x, y) => rank(x) - rank(y))
            .map((page) => (
              <Listing
                key={page.id}
                page={page}
                check={a?.checks.find((c) => c.source === page.id)}
              />
            ))}
        </>
      )}
      {a ? (
        <div className="proposedTest">
          <h3>A hypothesis to test</h3>
          <p>{a.hypothesis}</p>
          <p>
            <b>Rival explanation</b> · {a.alternative}
          </p>
          <p>
            <b>Controlled test</b> · {a.test}
          </p>
          <p>
            <b>Measure</b> · {a.metric}
          </p>
          <p>
            <b>What would count against it</b> · {a.falsifier}
          </p>
          <p className="sub">Proposed only. No listings have been changed.</p>
        </div>
      ) : pending ? (
        <button onClick={refresh}>
          Investigation in progress · Refresh status
        </button>
      ) : (
        <>
          <p>
            I can check which products the answer favoured, look for {brand} and
            propose a test. I’ll keep the original citations separate from
            anything I find later.
          </p>
          <p className="sub">
            I’ll send the question, accepted answer, public product details (
            {brand} · {item} · {market}) and listing excerpts through OpenRouter
            to OpenAI. Up to two paid requests, one Exa search and eight
            read-only visits to public product pages. Your account pays for the
            requests.
          </p>
          {report && (
            <p role="alert">
              Check OpenRouter activity first. A new attempt may incur
              additional charges.
            </p>
          )}
          {connected ? (
            <button className="primary" disabled={busy} onClick={run}>
              {busy
                ? "Investigating offers…"
                : report
                  ? "Retry paid investigation"
                  : "Run paid investigation"}
            </button>
          ) : (
            <button className="primary" disabled={busy} onClick={connect}>
              Connect OpenRouter to investigate
            </button>
          )}
        </>
      )}
    </section>
  );
}
