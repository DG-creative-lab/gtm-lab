import { useEffect, useState } from "react";
import { post, workspaceFetch } from "../../workspace";

const tasks = {
  identity: "Product identity",
  destination: "Storefront links",
  offers: "Offers and stock",
  visibility: "AI visibility",
  research: "Research planning",
};
type Task = keyof typeof tasks;
type Draft = {
  task: Task;
  title: string;
  trigger: string;
  steps: string[];
  stop: string;
  exception: string;
  owner_team?: string | null;
};
export type Proposal = {
  brand: string;
  version: number;
  sku: string;
  draft: Draft;
};
type Entry = {
  id: string;
  version: number;
  data: {
    brand: string;
    market: string;
    products: { item: string; sku: string }[];
  };
};
type Edit = {
  brand: string;
  version: number;
  sku: string | null;
  task: Task;
  draft: Draft | null;
  expected: number;
  expires: string | null;
  source?: string;
};
type Revision = { revision: number; approved_at: number; edit: Edit };
type Review = {
  preview: { edit: Edit; subject: string; market: string };
  digest: string;
};
const blank: Draft = {
  task: "identity",
  title: "",
  trigger: "",
  steps: [""],
  stop: "",
  exception: "",
};
const api = "/api/knowledge/procedures/";
async function request(path: string, body?: unknown) {
  const r = await (body ? post(api + path, body) : workspaceFetch(api + path));
  const value = await r.json();
  if (!r.ok)
    throw Error(
      typeof value.detail === "string"
        ? value.detail
        : value.detail?.[0]?.msg || "Could not load procedures.",
    );
  return value;
}
export function Checklist({ draft }: { draft: Draft }) {
  return (
    <div className="methodText">
      <strong>{draft.title}</strong>
      <p>{draft.trigger}</p>
      {draft.owner_team && (
        <p>
          <b>Responsible team</b> · {draft.owner_team}
        </p>
      )}
      <ol>
        {draft.steps.map((s, i) => (
          <li key={i}>{s}</li>
        ))}
      </ol>
      <p>
        <b>Stop condition</b> · {draft.stop}
      </p>
      <p>
        <b>Exception</b> · {draft.exception}
      </p>
    </div>
  );
}

export function Procedures({
  entry,
  source,
  proposal,
  back,
}: {
  entry: Entry;
  source?: string;
  proposal?: Proposal;
  back: () => void;
}) {
  const [rows, setRows] = useState<Revision[]>();
  const [draft, set] = useState<Draft | undefined>(proposal?.draft);
  const [sku, scope] = useState(proposal?.sku || "");
  const [expires, expiry] = useState("");
  const [pending, review] = useState<Review>();
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  const [message, notify] = useState("");
  const [refresh, reload] = useState(0);
  useEffect(() => {
    let disposed = false;
    request(entry.id + "/" + entry.version)
      .then((data) => {
        if (!disposed) setRows(data);
      })
      .catch((e) => {
        if (!disposed) fail(e.message);
      });
    return () => {
      disposed = true;
    };
  }, [entry.id, entry.version, refresh]);
  const latest = rows?.filter(
    (r, i, all) =>
      all.findIndex(
        (v) => v.edit.task === r.edit.task && v.edit.sku === r.edit.sku,
      ) === i,
  );
  const current = latest?.find(
    (r) => r.edit.task === draft?.task && (r.edit.sku || "") === sku,
  );
  const action = pending?.preview.edit;
  const subject = pending
    ? pending.preview.subject +
      " · " +
      pending.preview.market +
      " · v" +
      pending.preview.edit.version
    : entry.data.brand + " · " + entry.data.market + " · v" + entry.version;
  const previous =
    action &&
    rows?.find(
      (r) =>
        r.edit.brand === action.brand &&
        r.edit.task === action.task &&
        r.edit.sku === action.sku &&
        r.revision === action.expected,
    );
  function edit(value?: Draft, product = "", until = "") {
    set(value);
    scope(product);
    expiry(until);
    review(undefined);
    fail("");
    notify("");
  }
  async function save(revoke = false) {
    if (!draft || busy || !rows) return;
    wait(true);
    fail("");
    try {
      if (pending) {
        const saved = await request("approve", { ...pending, approved: true });
        edit();
        notify(
          (saved.revoked ? "Revoked" : "Approved") +
            " · Revision " +
            saved.revision,
        );
        setRows(undefined);
        reload((v) => v + 1);
      } else {
        const payload: Edit = {
          brand: entry.id,
          version: entry.version,
          sku: sku || null,
          task: draft.task,
          expected: current?.revision || 0,
          draft: revoke
            ? null
            : {
                ...draft,
                owner_team: draft.owner_team?.trim() || undefined,
                steps: draft.steps.map((s) => s.trim()).filter(Boolean),
              },
          expires: revoke ? null : expires || null,
          ...(source && !revoke ? { source } : {}),
        };
        review(await request("preview", payload));
      }
    } catch (e) {
      fail(e instanceof Error ? e.message : "Could not save procedure.");
    } finally {
      wait(false);
    }
  }
  return (
    <section className="planner knowledgeEditor procedureEditor">
      <div className="knowledgeHeading">
        <strong>{subject}</strong>
        <button type="button" disabled={busy} onClick={back}>
          {source ? "Close" : "Back"}
        </button>
      </div>
      {message && <p role="status">{message}</p>}
      {!rows ? (
        <p>
          {error
            ? "Refresh the library to check the current brand version."
            : "Checking versions…"}
        </p>
      ) : draft ? (
        <>
          {action ? (
            <>
              <h3>{action.draft ? "Review procedure" : "Review revocation"}</h3>
              <p>
                {tasks[action.task]} · {action.sku || "All products"} · Revision{" "}
                {action.expected + 1}
                {action.expires ? " · Through " + action.expires : ""}
              </p>
              {previous?.edit.draft && (
                <details open>
                  <summary>Previous revision {previous.revision}</summary>
                  <Checklist draft={previous.edit.draft} />
                </details>
              )}
              {action.draft ? (
                <>
                  <Checklist draft={action.draft} />
                  <p className="sub">
                    Applies to matching campaigns with this brand version. A
                    connected model may receive this guidance. Approval grants
                    no new permissions.
                  </p>
                </>
              ) : (
                <p>
                  Future turns will stop using this revision. A broader brand
                  procedure may still apply. Past answers stay in their chats.
                </p>
              )}
              <div className="planActions">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    review(undefined);
                    fail("");
                  }}
                >
                  Edit
                </button>
                <button
                  type="button"
                  className="primary"
                  disabled={busy}
                  onClick={() => save()}
                >
                  {action.draft ? "Approve procedure" : "Confirm revocation"}
                </button>
              </div>
            </>
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void save();
              }}
            >
              <h3>
                {source ? "Edit suggested procedure" : "Procedure details"}
              </h3>
              <p className="sub">
                One procedure per task and scope. A product procedure takes
                priority over the brand default. Use plain business instructions
                without credentials, links or personal details.
              </p>
              <div className="pair">
                <label>
                  Task
                  <select
                    disabled={busy}
                    value={draft.task}
                    onChange={(e) =>
                      set({ ...draft, task: e.target.value as Task })
                    }
                  >
                    {Object.entries(tasks).map(([key, v]) => (
                      <option key={key} value={key}>
                        {v}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Applies to
                  <select
                    disabled={busy}
                    value={sku}
                    onChange={(e) => scope(e.target.value)}
                  >
                    <option value="">All products</option>
                    {entry.data.products.map((p) => (
                      <option key={p.sku} value={p.sku}>
                        {p.item} · {p.sku}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              {current?.edit.draft && (
                <p className="sub">
                  Replaces revision {current.revision} of “
                  {current.edit.draft.title}” after approval.
                </p>
              )}
              <label>
                Procedure name
                <input
                  required
                  maxLength={140}
                  disabled={busy}
                  value={draft.title}
                  onChange={(e) => set({ ...draft, title: e.target.value })}
                />
              </label>
              <label>
                When to use it
                <input
                  required
                  minLength={4}
                  maxLength={280}
                  disabled={busy}
                  value={draft.trigger}
                  onChange={(e) => set({ ...draft, trigger: e.target.value })}
                />
              </label>
              <label>
                Responsible team · optional
                <input
                  maxLength={140}
                  disabled={busy}
                  value={draft.owner_team ?? ""}
                  placeholder="Team or desk responsible for the next step"
                  onChange={(e) =>
                    set({ ...draft, owner_team: e.target.value })
                  }
                />
              </label>
              <label>
                Steps · one per line, up to six
                <textarea
                  required
                  rows={4}
                  disabled={busy}
                  value={draft.steps.join("\n")}
                  onChange={(e) =>
                    set({ ...draft, steps: e.target.value.split("\n") })
                  }
                />
              </label>
              <label>
                When to stop
                <input
                  required
                  minLength={4}
                  maxLength={280}
                  disabled={busy}
                  value={draft.stop}
                  onChange={(e) => set({ ...draft, stop: e.target.value })}
                />
              </label>
              <label>
                Exception
                <input
                  required
                  minLength={4}
                  maxLength={280}
                  disabled={busy}
                  value={draft.exception}
                  onChange={(e) => set({ ...draft, exception: e.target.value })}
                />
              </label>
              <label>
                Valid through · optional, UTC
                <input
                  type="date"
                  disabled={busy}
                  value={expires}
                  onChange={(e) => expiry(e.target.value)}
                />
              </label>
              <div className="planActions">
                {!source && (
                  <button type="button" disabled={busy} onClick={() => edit()}>
                    Cancel
                  </button>
                )}
                {current?.edit.draft && !source && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => save(true)}
                  >
                    Revoke
                  </button>
                )}
                <button className="primary" disabled={busy}>
                  Preview procedure
                </button>
              </div>
            </form>
          )}
        </>
      ) : (
        !source && (
          <>
            <h3>Workspace procedures</h3>
            <p className="sub">
              In a project using this brand, ask the agent to draft a procedure
              or write one here. A new brand version requires a fresh approval.
            </p>
            {latest?.map(({ edit: r, revision }) => {
              const state = !r.draft
                ? "Revoked"
                : entry.version !== r.version
                  ? "Review required"
                  : r.expires &&
                      r.expires < new Date().toISOString().slice(0, 10)
                    ? "Expired"
                    : "Active";
              return (
                <div
                  className="catalogueEntry"
                  key={JSON.stringify([r.task, r.sku])}
                >
                  <strong>{r.draft?.title || tasks[r.task]}</strong>
                  <p>
                    {tasks[r.task]} · {r.sku || "All products"} · {state} · v
                    {revision}
                  </p>
                  <details>
                    <summary>Version history</summary>
                    {rows
                      .filter(
                        (x) => x.edit.task === r.task && x.edit.sku === r.sku,
                      )
                      .map((x) => (
                        <section key={x.revision}>
                          <p>
                            Revision {x.revision} ·{" "}
                            {new Date(
                              x.approved_at * 1000,
                            ).toLocaleDateString()}{" "}
                            · {x.edit.source ? "Chat draft" : "Manual review"}
                            {x.edit.expires
                              ? " · Through " + x.edit.expires
                              : ""}
                          </p>
                          {x.edit.draft ? (
                            <Checklist draft={x.edit.draft} />
                          ) : (
                            <p>Revoked</p>
                          )}
                        </section>
                      ))}
                  </details>
                  {r.draft &&
                    (!r.sku ||
                      entry.data.products.some((p) => p.sku === r.sku)) && (
                      <button
                        type="button"
                        onClick={() =>
                          edit(r.draft!, r.sku || "", r.expires || "")
                        }
                      >
                        Review or amend
                      </button>
                    )}
                </div>
              );
            })}
            <button
              type="button"
              className="primary"
              onClick={() => edit(blank)}
            >
              New procedure
            </button>
          </>
        )
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}

export function SuggestedProcedure({
  pin,
  proposal,
  source,
}: {
  pin: import("./Knowledge").Pin;
  proposal: Proposal;
  source: string;
}) {
  const [review, show] = useState(false);
  if (
    pin.id !== proposal.brand ||
    pin.version !== proposal.version ||
    pin.sku !== proposal.sku
  )
    return null;
  return (
    <div className="catalogueEntry">
      <Checklist draft={proposal.draft} />
      {review ? (
        <Procedures
          entry={{
            id: pin.id,
            version: pin.version,
            data: {
              brand: pin.brand,
              market: pin.market,
              products: [pin.product],
            },
          }}
          proposal={proposal}
          source={source}
          back={() => show(false)}
        />
      ) : (
        <button className="primary" onClick={() => show(true)}>
          Review draft
        </button>
      )}
    </div>
  );
}
