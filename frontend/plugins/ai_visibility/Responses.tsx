import { workspaceFetch } from "../../workspace";
import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, Copy, Plus, X, Download, Check } from "lucide-react";
import type { Workspace } from "../../workspace";
import type { Profile } from "../../campaign";
import { labels, reviewOptions } from "./study";

export type Task = {
  prompt: string;
  surface: string;
  label: string;
  track: string;
  fit: Profile["expected"];
  guidance: string;
  repeat: number;
};
type Candidate = {
  sku?: string;
  variant_url?: string;
  label: string;
  blend: string;
  pack: number | null;
  url: string;
  availability: string;
  price?: string;
  one_off?: boolean;
  one_off_price?: string;
  product_id: string | null;
};
export type Match = {
  quote: string;
  role: string;
  rank: number | null;
  pick: boolean;
  link: string;
  purchase_terms?: "One-off" | "Subscription only" | "Unclear" | null;
  result?: { state: string; reason: string; candidates: Candidate[] };
};
type RecordRow = Workspace["entries"][number];
const home: Record<string, string> = {
  "ChatGPT Search": "https://chatgpt.com/",
  "Meta Muse": "https://muse.ai/",
  "Google AI Mode": "https://www.google.com/",
  "Google AI Overviews": "https://www.google.co.uk/",
};
function EvidenceLine({ m }: { m: Match }) {
  return m.result ? (
    <div className="rcResult">
      <strong>{m.result.state}</strong> · {m.result.reason}
      {m.result.candidates.map((r) => (
        <div key={r.url + r.blend}>
          <a href={r.url} target="_blank" rel="noreferrer">
            {r.label} ↗
          </a>{" "}
          · {r.blend} · {r.pack || "?"} pods{" "}
          {r.price && r.price !== r.one_off_price && " · Displayed " + r.price}{" "}
          · {r.availability}
          {r.one_off === true &&
            (r.one_off_price
              ? " · One-off " + r.one_off_price
              : " · One-off price unreviewed")}
          {r.one_off === false && " · Subscription required"}
          {r.sku && " · " + r.sku}{" "}
          {r.variant_url && (
            <a href={r.variant_url} target="_blank" rel="noreferrer">
              View variant ↗
            </a>
          )}
          {r.product_id && " · " + r.product_id}
        </div>
      ))}
    </div>
  ) : null;
}
function Saved({
  item,
  data,
  discover,
}: {
  item: RecordRow;
  data: Workspace;
  discover: () => void;
}) {
  const { feedback, revision } = data.discovery;
  const current = feedback.current[item.slot];
  const changed = current && item.catalogue !== revision;
  const linked = feedback.links.some((l) =>
    l.uses.some((u) => u.slot === item.slot),
  );

  return (
    <div className="rcSaved">
      <small>
        {item.observed_at} ·{" "}
        {item.setup ||
          [item.location, item.gl, item.hl].filter(Boolean).join(" · ")}
      </small>
      {item.conditions && (
        <small>
          {" "}
          · {item.conditions.session} · settings {item.conditions.settings}
        </small>
      )}
      <p>{item.prompt}</p>
      {linked && (
        <button onClick={discover}>
          Check linked offers <ArrowUpRight />
        </button>
      )}
      {changed && (
        <p className="rcNotice">
          Original review preserved. Comparing catalogue{" "}
          {item.catalogue?.slice(0, 8)} with {revision.slice(0, 8)}. Only
          product identification is re-evaluated.
        </p>
      )}
      {item.origin === "serpapi" && (
        <p className="sub">
          SerpApi · {item.representation?.replaceAll("_", " ")} · Unscored
        </p>
      )}
      {item.reason && <strong>{item.reason} · Unscored</strong>}
      {item.text && <blockquote>{item.text}</blockquote>}
      {typeof item.review === "object" && (
        <p>
          <b>{labels[item.review.label]}</b> · {item.review.note}{" "}
          {item.review.source}
        </p>
      )}
      {item.matches?.map((m, i) => (
        <div key={i} className="rcMatch">
          <strong>
            {m.role}
            {m.rank && " · #" + m.rank}
            {m.pick && " · First pick"}
            {m.purchase_terms && " · " + m.purchase_terms}
          </strong>
          <p>{m.quote}</p>
          {m.link && <p>{m.link}</p>}
          {changed && current[i] ? (
            <>
              <div>
                At capture · {m.result?.state} → Current · {current[i].state}
              </div>
              <EvidenceLine m={{ ...m, result: current[i] }} />
              <details>
                <summary>Original catalogue evidence</summary>
                <EvidenceLine m={m} />
              </details>
            </>
          ) : (
            <EvidenceLine m={m} />
          )}
        </div>
      ))}
      {!!item.sources?.length && (
        <details>
          <summary>Sources · {item.sources.length}</summary>
          {item.sources.map((s, i) => (
            <p key={i}>{s}</p>
          ))}
        </details>
      )}
    </div>
  );
}
function exportRows(data: Workspace) {
  const url = URL.createObjectURL(
    new Blob(
      [
        JSON.stringify(
          {
            project: data.project.name,
            replication: data.replication,
            tasks: data.tasks,
            observations: data.entries,
            currentCatalogue: data.discovery.revision,
            feedback: data.discovery.feedback,
          },
          null,
          2,
        ),
      ],
      { type: "application/json" },
    ),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = "ai-responses.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}

export function Responses({
  data,
  initial,
  recordSlot,
  clearRecord,
  chooseSlot,
  history,
  showHistory,
  platforms,
  refresh,
  inspect,
  discover,
}: {
  data: Workspace;
  initial: string;
  recordSlot: string;
  clearRecord: () => void;
  chooseSlot: (id: string) => void;
  history: boolean;
  showHistory: (show: boolean) => void;
  platforms: () => void;
  refresh: () => Promise<void>;
  inspect: () => void;
  discover: () => void;
}) {
  const tasks = data.tasks,
    ids = Object.keys(tasks);
  const id = initial;
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const task = tasks[id];
  const selectedRecord = useRef<HTMLElement>(null);
  const showRecords = !!recordSlot || history || !task;
  useEffect(() => {
    if (recordSlot && selectedRecord.current) {
      selectedRecord.current.focus({ preventScroll: true });
      selectedRecord.current.scrollIntoView({ block: "nearest" });
    }
  }, [recordSlot]);
  if (!task && !recordSlot && !history)
    return (
      <div role="alert">
        <p>
          This question is unavailable in the current project. Choose a platform
          and question before copying or saving an answer.
        </p>
        <button onClick={platforms}>Choose a platform</button>
      </div>
    );
  const groupFor = (track: string) =>
    track === "Validation" || track === "Planned" ? track : "Generated";
  const group = groupFor(task?.track ?? "Generated");
  const subset = ids.filter((k) => groupFor(tasks[k].track) === group);
  const surfaces = [...new Set(subset.map((k) => tasks[k].surface))];
  const choices = subset.filter((k) => tasks[k].surface === task?.surface);
  const saved = (key: string) =>
    data.entries.find((r) => r.slot === key || r.slot === "field:" + key);
  function choose(k: string) {
    chooseSlot(k);
    setNotice("");
  }
  return (
    <div className="responses">
      <div className="rcTitle">
        <h1>AI responses</h1>
        <button onClick={platforms}>
          Shopper platforms <ArrowUpRight />
        </button>
        <button
          title="Export all project responses"
          aria-label="Export responses"
          onClick={() => exportRows(data)}
        >
          <Download />
        </button>
      </div>
      <p className="sub">
        {data.knowledge.brief.market} · {data.knowledge.brief.item} ·{" "}
        {data.coverage.reviewed} of {data.coverage.planned} planned answers
        reviewed
      </p>
      {!showRecords && task && (
        <p className="rcRoute">
          <strong>
            {task.surface} · {task.track}
          </strong>{" "}
          ·{" "}
          {task.surface.startsWith("Google")
            ? "Capture the visible answer or select SerpApi below to import JSON or run a search. Provider results stay separate."
            : task.surface === "ChatGPT Dots"
              ? "Get permission before sending this question."
              : "Run this question on the platform, then paste and review the first answer."}{" "}
          Opening a question sends nothing.
        </p>
      )}
      <div className="rcTabs">
        {["Planned", "Generated", "Validation"].map((g) => {
          const keys = ids.filter((k) => groupFor(tasks[k].track) === g);
          return (
            keys.length > 0 && (
              <button
                key={g}
                aria-pressed={!showRecords && g === group}
                disabled={busy}
                onClick={() => {
                  clearRecord();
                  showHistory(false);
                  if (!task || g !== group)
                    choose(keys.find((k) => !saved(k)) || keys[0]);
                }}
              >
                {g} · {keys.length}
              </button>
            )
          );
        })}
        <button
          disabled={busy}
          aria-pressed={showRecords}
          onClick={() => showHistory(true)}
        >
          Records · {data.entries.length}
        </button>
      </div>
      {notice && (
        <p className="rcNotice" role="status">
          {notice}
        </p>
      )}
      {showRecords ? (
        <>
          {recordSlot && !data.entries.some((r) => r.slot === recordSlot) && (
            <p role="status">
              This saved answer is unavailable in this project.
            </p>
          )}
          <p className="sub">
            Only planned consumer reviews contribute to the baseline. Provider
            results, generated tasks and missing answers remain separate.
          </p>
          {!!data.discovery.feedback.links.length && (
            <button onClick={discover}>
              Linked offers · {data.discovery.feedback.links.length}{" "}
              <ArrowUpRight />
            </button>
          )}
          <button className="primary" onClick={inspect}>
            Ask about reviewed matches <ArrowUpRight />
          </button>
          {data.entries.length === 0 && (
            <p>No observations yet. Start with a shopper question.</p>
          )}
          {[...data.entries]
            .sort((a, b) => b.observed_at.localeCompare(a.observed_at))
            .map((r) => (
              <details
                className="rcArchive"
                key={r.slot}
                open={r.slot === recordSlot || undefined}
              >
                <summary
                  ref={r.slot === recordSlot ? selectedRecord : undefined}
                >
                  {r.surface || data.plan[r.slot]?.surface} ·{" "}
                  {r.origin === "operator"
                    ? "Planned"
                    : r.origin === "serpapi"
                      ? "Provider"
                      : r.origin === "missing"
                        ? "Missing"
                        : data.tasks[r.task || ""]?.track || "Exploratory"}{" "}
                  · {r.observed_at.slice(0, 10)} · {r.task || r.slot}
                </summary>
                <Saved item={r} data={data} discover={discover} />
              </details>
            ))}
        </>
      ) : (
        <>
          {group === "Generated" && (
            <p className="sub">
              Unbranded trials vary the machine or add a composting preference.
              These questions never replace approved prompts.
            </p>
          )}
          <div className="rcGrid">
            <label>
              Platform
              <select
                value={task.surface}
                disabled={busy}
                onChange={(e) =>
                  choose(
                    subset.find((k) => tasks[k].surface === e.target.value)!,
                  )
                }
              >
                {surfaces.map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </label>
            <label>
              Shopper question
              <select
                disabled={busy}
                value={id}
                onChange={(e) => choose(e.target.value)}
              >
                {choices.map((k) => (
                  <option key={k} value={k}>
                    {saved(k) ? "✓ " : ""}
                    {group === "Planned" ? k + " · " : ""}
                    {tasks[k].label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <Capture
            key={id}
            {...{ data, id, task, busy, setBusy, discover }}
            entry={saved(id)}
            done={async (msg) => {
              await refresh();
              setNotice(msg);
              showHistory(true);
            }}
          />
        </>
      )}
    </div>
  );
}

function Capture({
  data,
  id,
  task,
  busy,
  setBusy,
  entry,
  discover,
  done,
}: {
  data: Workspace;
  id: string;
  task: Task;
  busy: boolean;
  setBusy: (b: boolean) => void;
  entry?: RecordRow;
  discover: () => void;
  done: (msg: string) => Promise<void>;
}) {
  const [text, setText] = useState(""),
    [sources, setSources] = useState(""),
    [error, setError] = useState(""),
    [hint, setHint] = useState("");
  const [consent, setConsent] = useState(false),
    [mode, setMode] = useState("Answer");
  const [lines, setLines] = useState<Match[]>(),
    [confirmed, setConfirmed] = useState(false);
  const protocol =
    task.track === "Planned" && data.replication?.rounds
      ? data.replication
      : null;
  const dot = task.surface === "ChatGPT Dots",
    google = task.surface.startsWith("Google"),
    allowed = !dot || consent;
  const base = "/api/projects/" + data.project.id + "/responses/";
  const sourceList = sources
    .split(/\n/)
    .map((s) => s.trim())
    .filter(Boolean);
  const payload = { task: id, prompt: task.prompt };
  async function send(action: string, body: object, key = "") {
    const response = await workspaceFetch(base + action, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(key ? { "X-SerpApi-Key": key } : {}),
      },
      body: JSON.stringify({ ...payload, ...body }),
    });
    const result = await response.json();
    if (!response.ok)
      throw Error(
        typeof result.detail === "string"
          ? result.detail
          : "Please check the answer and settings.",
      );
    return result;
  }
  async function act(run: () => Promise<void>) {
    setBusy(true);
    setError("");
    setHint("");
    try {
      await run();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Please try again.");
    } finally {
      setBusy(false);
    }
  }
  function edit(next: Match[]) {
    setLines(next);
    setConfirmed(false);
  }
  function update(index: number, patch: Partial<Match>) {
    edit(
      lines!.map((m, i) =>
        i === index ? { ...m, ...patch, result: undefined } : m,
      ),
    );
  }
  function analysis() {
    void act(async () => {
      const result = await send("analyse", {
        text,
        sources: sourceList,
        lines: lines?.map(({ result, ...m }) => m),
      });
      setLines(result.matches);
      setConfirmed(true);
    });
  }
  return (
    <>
      <div className="rcPrompt">
        <small>
          {task.track} · {task.surface}
        </small>
        <p>{task.prompt}</p>
        <div className="rcControls">
          <button
            type="button"
            disabled={!allowed}
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(task.prompt);
                setHint("Question copied.");
              } catch {
                setHint("Select the question above to copy it.");
              }
            }}
          >
            <Copy />
            Copy question
          </button>
          {home[task.surface] && (
            <a href={home[task.surface]} target="_blank" rel="noreferrer">
              Open {task.surface}
              <ArrowUpRight />
            </a>
          )}
          {hint && <small role="status">{hint}</small>}
        </div>
      </div>
      {entry ? (
        <Saved item={entry} data={data} discover={discover} />
      ) : data.pilot ? (
        <p className="sub">
          The demo shows planned questions. Live collection and importing
          answers are disabled.
        </p>
      ) : (
        <>
          <p className="sub">{task.guidance}</p>
          {protocol && (
            <p className="rcNotice">
              Round {task.repeat} · {protocol.session} · Fresh conversation with
              fixed settings. Record the actual time, including seconds.{" "}
              {protocol.next &&
                protocol.next.slot !== id &&
                "Next scheduled slot is " + protocol.next.slot + "."}
            </p>
          )}
          {dot && (
            <>
              <blockquote>
                I’m studying how assistants select products for a private
                prototype. May I save a redacted answer to a fictional UK
                shopping question? Please use only public sources and the
                supplied facts. Avoid personal history, connected services and
                purchases. Can you confirm these limits?
              </blockquote>
              <label className="rcConfirm">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(e) => setConsent(e.target.checked)}
                />
                The owner permitted this private case and the assistant
                acknowledged the limits.
              </label>
            </>
          )}
          <div className="rcControls rcModes">
            {["Answer", ...(google ? ["SerpApi"] : []), "No answer"].map(
              (m) => (
                <button
                  key={m}
                  disabled={busy}
                  aria-pressed={mode === m}
                  onClick={() => {
                    setError("");
                    setMode(m);
                  }}
                >
                  {m}
                </button>
              ),
            )}
          </div>
          {mode === "SerpApi" ? (
            <div className="rcProvider">
              <p>
                Import a UK English {task.surface} result for this exact
                question or run a search. Provider samples stay outside the
                consumer baseline.
              </p>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const f = new FormData(e.currentTarget).get("file") as File;
                  void act(async () => {
                    if (!f.size || f.size > 2000000)
                      throw Error("Choose a JSON export up to 2 MB.");
                    await send("google", { raw: await f.text() });
                    await done("Provider result saved separately.");
                  });
                }}
              >
                <label>
                  SerpApi JSON
                  <input name="file" type="file" accept=".json" required />
                </label>
                <button disabled={busy} className="primary">
                  Import result
                </button>
              </form>
              <details>
                <summary>Run a live UK search with your key</summary>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    const key = String(
                      new FormData(e.currentTarget).get("key"),
                    );
                    e.currentTarget.reset();
                    void act(async () => {
                      await send("google", { live: true }, key);
                      await done("Provider result saved separately.");
                    });
                  }}
                >
                  <p>
                    Send this question and key to SerpApi for London, UK. Uses{" "}
                    {task.surface === "Google AI Overviews"
                      ? "up to two requests including panel retrieval"
                      : "one request"}{" "}
                    from your quota. The key is discarded.
                  </p>
                  <label>
                    SerpApi key
                    <input
                      type="password"
                      name="key"
                      required
                      minLength={20}
                      autoComplete="off"
                    />
                  </label>
                  <button disabled={busy} className="primary">
                    Run UK search
                  </button>
                </form>
              </details>
            </div>
          ) : mode === "No answer" ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                void act(async () => {
                  await send("missing", {
                    reason: f.get("reason"),
                    setup: f.get("setup"),
                  });
                  await done("Attempt recorded. The question stays open.");
                });
              }}
            >
              <label>
                Outcome
                <select name="reason">
                  {[
                    "Access blocked",
                    "Unavailable",
                    "Contaminated session",
                    "Partial answer",
                    ...(task.surface === "Google AI Overviews"
                      ? ["No AI panel"]
                      : []),
                  ].map((m) => (
                    <option key={m}>{m}</option>
                  ))}
                </select>
              </label>
              <label>
                Session and reason
                <input name="setup" maxLength={500} required />
              </label>
              <button className="primary" disabled={busy}>
                Log unscored attempt
              </button>
            </form>
          ) : (
            allowed && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const f = new FormData(e.currentTarget);
                  void act(async () => {
                    if (!confirmed || !lines)
                      throw Error("Check catalogue matches before saving.");
                    await send("review", {
                      text,
                      sources: sourceList,
                      lines: lines.map(({ result, ...m }) => m),
                      revision: data.discovery.revision,
                      consent,
                      confirmed: f.has("confirm"),
                      conditions: protocol
                        ? {
                            session: f.get("session"),
                            settings: f.get("settings"),
                          }
                        : undefined,
                      observed_at: new Date(
                        String(f.get("date")),
                      ).toISOString(),
                      setup: f.get("setup"),
                      review: {
                        label: f.get("label"),
                        note: f.get("note"),
                        source: f.get("url") || null,
                      },
                    });
                    await done(
                      "Reviewed answer saved. Its original text and matches are locked.",
                    );
                  });
                }}
              >
                <label>
                  First response
                  <textarea
                    required
                    maxLength={32000}
                    placeholder="Paste the complete, redacted first answer. Include visible cards and ads on separate lines."
                    value={text}
                    onChange={(e) => {
                      setText(e.target.value);
                      setLines(undefined);
                      setConfirmed(false);
                    }}
                  />
                </label>
                <label>
                  Visible links · one per line
                  <textarea
                    rows={2}
                    className="short"
                    value={sources}
                    onChange={(e) => {
                      setSources(e.target.value);
                      setConfirmed(false);
                    }}
                    placeholder="https://…"
                  />
                </label>
                {lines && (
                  <>
                    <h3>Review the shortlist</h3>
                    <p className="sub">
                      For a verified endorsement, confirm the exact offer, the
                      shopper’s machine and any price, pack or subscription
                      constraints. Use the matched offer URL below. Catalogue
                      prices and order options reflect the last review. If the
                      shopper asks to buy without subscribing, check that the
                      recommendation offers a one-off purchase and that the
                      source review records its one-off price.
                    </p>
                    <p className="sub">
                      Check each excerpt against the answer. Add missed
                      products, remove irrelevant lines and separate ads from
                      organic picks. A source citation alone never proves
                      endorsement.
                    </p>
                    {lines.map((m, i) => (
                      <div className="rcMatch" key={i}>
                        <div className="rcTitle">
                          <strong>Excerpt {i + 1}</strong>
                          <button
                            type="button"
                            aria-label={"Remove excerpt " + (i + 1)}
                            onClick={() =>
                              edit(lines.filter((_, j) => i !== j))
                            }
                          >
                            <X />
                          </button>
                        </div>
                        <textarea
                          aria-label={"Excerpt " + (i + 1)}
                          required
                          className="short"
                          maxLength={1200}
                          value={m.quote}
                          onChange={(e) => update(i, { quote: e.target.value })}
                        />
                        <div className="rcGrid">
                          <label>
                            Role
                            <select
                              value={m.role}
                              onChange={(e) =>
                                update(i, {
                                  role: e.target.value,
                                  rank: null,
                                  pick: false,
                                  purchase_terms: null,
                                })
                              }
                            >
                              {[
                                "Unclassified",
                                "Recommended",
                                "Mention",
                                "Excluded",
                                "Sponsored",
                                "Citation",
                              ].map((r) => (
                                <option key={r}>{r}</option>
                              ))}
                            </select>
                          </label>
                          <label>
                            Product link
                            <select
                              value={m.link}
                              onChange={(e) =>
                                update(i, { link: e.target.value })
                              }
                            >
                              <option value="">Use excerpt only</option>
                              {sourceList.map((s, j) => (
                                <option key={j}>{s}</option>
                              ))}
                            </select>
                          </label>
                        </div>
                        {m.role === "Recommended" && (
                          <div className="rcGrid">
                            <label>
                              Organic position
                              <input
                                type="number"
                                min="1"
                                max="30"
                                value={m.rank ?? ""}
                                onChange={(e) =>
                                  update(i, {
                                    rank: Number(e.target.value) || null,
                                  })
                                }
                              />
                            </label>
                            <label>
                              Purchase terms in the excerpt
                              <select
                                value={m.purchase_terms ?? ""}
                                onChange={(e) =>
                                  update(i, {
                                    purchase_terms: (e.target.value ||
                                      null) as Match["purchase_terms"],
                                  })
                                }
                              >
                                <option value="">Choose terms</option>
                                <option value="One-off">
                                  One-off purchase offered
                                </option>
                                <option value="Subscription only">
                                  Subscription only
                                </option>
                                <option value="Unclear">
                                  Unstated or unclear
                                </option>
                              </select>
                            </label>
                            <label className="rcConfirm">
                              <input
                                type="checkbox"
                                checked={m.pick}
                                onChange={(e) =>
                                  update(i, { pick: e.target.checked })
                                }
                              />
                              Explicit first pick
                            </label>
                          </div>
                        )}
                        <EvidenceLine m={m} />
                      </div>
                    ))}
                    <button
                      type="button"
                      onClick={() =>
                        edit([
                          ...lines,
                          {
                            quote: "",
                            link: "",
                            role: "Unclassified",
                            rank: null,
                            pick: false,
                          },
                        ])
                      }
                    >
                      <Plus />
                      Add excerpt
                    </button>
                  </>
                )}
                <button
                  className="primary"
                  type="button"
                  disabled={busy || !text.trim()}
                  onClick={analysis}
                >
                  {confirmed ? <Check /> : null}
                  {lines ? "Recheck matches" : "Check catalogue matches"}
                </button>
                {lines && (
                  <>
                    <div className="rcGrid">
                      <label>
                        Observed at · local time
                        <input
                          type="datetime-local"
                          name="date"
                          step={protocol ? 1 : undefined}
                          required
                        />
                      </label>
                      <label>
                        Market, model and settings
                        <input
                          name="setup"
                          placeholder="UK · fresh session · search on"
                          maxLength={500}
                          required
                        />
                      </label>
                    </div>
                    {protocol && (
                      <div className="rcGrid">
                        <label>
                          Actual sign-in state
                          <select name="session" required defaultValue="">
                            <option disabled value="">
                              Choose actual state
                            </option>
                            <option value="signed in">Signed in</option>
                            <option value="signed out">Signed out</option>
                            <option value="unknown">Unknown</option>
                          </select>
                        </label>
                        <label>
                          Fresh conversation and same settings
                          <select name="settings" required defaultValue="">
                            <option disabled value="">
                              Check market, model, memory and search
                            </option>
                            <option value="matched">Yes, matched</option>
                            <option value="changed">
                              No, changed or reused
                            </option>
                            <option value="unknown">Unknown</option>
                          </select>
                        </label>
                      </div>
                    )}
                    <label>
                      {data.knowledge.brief.brand} in the first three options
                      <select name="label" required defaultValue="">
                        <option value="" disabled>
                          Choose a finding
                        </option>
                        {reviewOptions({
                          label: task.label,
                          expected: task.fit,
                          aliases: [],
                        }).map(([k, v]) => (
                          <option key={k} value={k}>
                            {v}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Reviewed offer URL · required for fit decisions
                      <input type="url" name="url" />
                    </label>
                    <label>
                      Review evidence
                      <input name="note" required maxLength={1000} />
                    </label>
                    <label className="rcConfirm">
                      <input required name="confirm" type="checkbox" />I checked
                      this redacted first answer, its session conditions, links
                      and ranking. No simulated content is included.
                    </label>
                    <button disabled={!confirmed || busy} className="primary">
                      Save reviewed answer
                    </button>
                  </>
                )}
              </form>
            )
          )}
          {busy && <p role="status">Checking this task…</p>}
          {error && <p role="alert">{error}</p>}
        </>
      )}
    </>
  );
}
