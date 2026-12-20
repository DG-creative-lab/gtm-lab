import { useState } from "react";
import { ArrowRight, Globe, ClipboardCheck, FlaskConical } from "lucide-react";
import { workspaceFetch, type Workspace } from "../../workspace";
import { Queue } from "./ReviewQueue";
import { InvestigationPanel, type Investigation } from "./InvestigationPanel";

type Run = {
  id: string;
  time: string;
  prompt: string;
  case: string;
  text: string;
};
export type Trial = Run &
  (
    | {
        origin: "web";
        status: "running" | "review" | "failed" | "accepted" | "rejected";
        message?: string;
        sources: string[];
        model: string;
        engine: string;
        investigation?: Investigation;
        searches?: number | null;
        mention: boolean;
      }
    | {
        origin: "simulation";
        requirement: string;
        current: string;
        proposed: string;
      }
  );
const modes = ["Web search", "Observed answer", "Copy simulation"] as const;
type Mode = (typeof modes)[number];

export function supportsEvidence(slot?: { surface: string }) {
  return (
    !!slot &&
    ["ChatGPT Search", "Meta Muse", "Google AI Mode"].includes(slot.surface)
  );
}

function visibleLinks(text: string) {
  let visible = "";
  let start = 0;
  for (const match of text.matchAll(/\[([^\]\r\n]+)\]\(https?:\/\//g)) {
    if (match.index < start) continue;
    let end = match.index + match[0].length;
    let depth = 1;
    while (end < text.length && !/[\r\n]/.test(text[end]) && depth) {
      if (text[end] === "\\" && end + 1 < text.length) {
        end += 2;
        continue;
      }
      if (text[end] === "(") depth++;
      else if (text[end] === ")") depth--;
      end++;
    }
    if (!depth) {
      visible += text.slice(start, match.index) + match[1];
      start = end;
    }
  }
  return visible + text.slice(start);
}

// Treat the answer as text. Only provider annotations below become links.
function AnswerText({ text }: { text: string }) {
  const readable = visibleLinks(text).replace(/\*\*/g, "");
  return (
    <>
      <div className="trialText">
        {readable.split(/\n\s*\n/).map((block, index) => {
          const lines = block.trim().split("\n");
          const cells = lines.map((line) =>
            line
              .replace(/^\||\|$/g, "")
              .split("|")
              .map((c) => c.trim()),
          );
          if (
            cells.length >= 3 &&
            cells[0].length > 1 &&
            cells[1].every((c) => /^:?-+:?$/.test(c)) &&
            cells.every((r) => r.length === cells[0].length)
          ) {
            return (
              <div className="trialTable" key={index}>
                <table>
                  <thead>
                    <tr>
                      {cells[0].map((v, i) => (
                        <th key={i}>{v}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {cells.slice(2).map((values, i) => (
                      <tr key={i}>
                        {values.map((v, j) => (
                          <td key={j}>{v}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          }
          return <p key={index}>{block}</p>;
        })}
      </div>
      {readable !== text && (
        <details>
          <summary>Original response</summary>
          <p className="trialText">{text}</p>
        </details>
      )}
      <h3>Sources returned by the search</h3>
      <p className="sub">
        A cited page may describe an option the model didn’t recommend.
      </p>
    </>
  );
}

export function CampaignEvidence({
  data,
  handle,
  connect,
  discuss,
  refresh,
  initial,
  capturing,
  openCapture,
}: {
  data: Workspace;
  handle?: string;
  connect: () => void;
  discuss: (slot: string) => void;
  refresh: () => Promise<void>;
  initial?: string;
  capturing?: boolean;
  openCapture: (slot: string) => void;
}) {
  const slots = Object.entries(data.plan).filter(([, s]) =>
    supportsEvidence(s),
  );
  const [selected, setSlot] = useState(initial);
  const slot =
    selected && supportsEvidence(data.plan[selected])
      ? selected
      : slots[0]?.[0] || "";
  const [mode, choose] = useState<Mode>(
    capturing ? "Observed answer" : "Web search",
  );
  const [busy, wait] = useState(false);
  const [error, notify] = useState("");
  const row = data.plan[slot];
  if (!row || data.campaign.replication || (data.pilot && !data.hosted))
    return null;
  const otherCapture = !data.pilot
    ? Object.keys(data.plan).find((id) => !supportsEvidence(data.plan[id]))
    : undefined;
  const trials = (data.experiments || [])
    .filter((t) => t.prompt === row.prompt && t.case === row.case)
    .sort((a, b) => b.time.localeCompare(a.time));
  const web = trials.find(
    (t): t is Trial & { origin: "web" } => t.origin === "web",
  );
  const copies = trials.filter((t) => t.origin === "simulation");
  const questions = Array.from(
    new Map(
      slots.map((pair) => [pair[1].case + "\n" + pair[1].prompt, pair]),
    ).values(),
  );
  const observed = slots.filter(
    ([k, s]) =>
      s.case === row.case &&
      s.prompt === row.prompt &&
      data.entries.some((e) => e.slot === k && e.origin === "operator"),
  );
  const stale =
    web?.status === "running" && Date.now() - Date.parse(web.time) > 180000;
  const canRun = !web || web.status === "failed" || stale;
  async function submit(action: string, params: Record<string, unknown> = {}) {
    if (busy) return;
    wait(true);
    notify("");
    try {
      const headers = new Headers({ "Content-Type": "application/json" });
      if ((action === "search" || action === "investigate") && handle)
        headers.set("X-GTM-Connection", handle);
      const response = await workspaceFetch(
        "/api/projects/" + data.project.id + "/evidence",
        {
          method: "POST",
          headers,
          body: JSON.stringify({
            action,
            slot,
            revision: data.revision,
            prompt: row.prompt,
            ...params,
          }),
        },
      );
      if (!response.ok) {
        const problem = await response.json();
        notify(
          response.status === 410
            ? "Reconnect OpenRouter to continue."
            : typeof problem.detail === "string"
              ? problem.detail
              : "Check this question and refresh the project.",
        );
      }
      await refresh();
    } catch {
      notify(
        "I couldn’t confirm the result. Refresh this project and check OpenRouter activity before retrying.",
      );
    } finally {
      wait(false);
    }
  }
  return (
    <section className="campaignEvidence" aria-label="Campaign evidence">
      <div className="evidenceHead">
        <h2>Campaign evidence</h2>
        <span>
          {observed.length} platform{" "}
          {observed.length === 1 ? "answer" : "answers"} ·{" "}
          {web?.status === "accepted"
            ? "1 accepted web result"
            : "0 accepted web results"}{" "}
          · {copies.length} {copies.length === 1 ? "simulation" : "simulations"}
        </span>
      </div>
      <div className="evidenceModes">
        {modes.map((label, i) => {
          const Icon = [Globe, ClipboardCheck, FlaskConical][i];
          return (
            <button
              key={label}
              disabled={busy}
              aria-pressed={mode === label}
              onClick={() => {
                choose(label);
                notify("");
              }}
            >
              <Icon size={16} />
              {label}
            </button>
          );
        })}
      </div>
      {mode !== "Observed answer" && (
        <>
          {questions.length > 1 && (
            <select
              aria-label="Shopper question"
              disabled={busy}
              value={
                questions.find(
                  ([, s]) => s.case === row.case && s.prompt === row.prompt,
                )?.[0]
              }
              onChange={(e) => {
                setSlot(e.target.value);
                notify("");
              }}
            >
              {questions.map(([k, s]) => (
                <option value={k} key={k}>
                  {data.campaign.profiles[s.case].label} · {s.prompt}
                </option>
              ))}
            </select>
          )}
          <blockquote>{row.prompt}</blockquote>
        </>
      )}
      {mode === "Web search" && (
        <>
          {canRun && (
            <>
              <p>
                I can look for products a shopper might find online. I’ll send
                only this question with search instructions to{" "}
                {data.model.openrouter} through OpenRouter, using Exa for up to
                one search and five results. Your account pays for the request.
              </p>
              <p className="sub">
                This is a model experiment. To measure what shoppers see on{" "}
                {Array.from(new Set(slots.map(([, s]) => s.surface))).join(
                  ", ",
                )}
                , choose Observed answer.
              </p>
              {web && (
                <p role="alert">
                  {web.message || "The previous request may still be running."}{" "}
                  Check OpenRouter activity first. A retry may cost extra.
                </p>
              )}
              {handle ? (
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() =>
                    submit("search", {
                      approved: true,
                      retry_of: web?.id || "",
                    })
                  }
                >
                  {busy
                    ? "Searching…"
                    : web
                      ? "Retry paid search"
                      : "Run one paid search"}{" "}
                  <ArrowRight size={16} />
                </button>
              ) : (
                <>
                  <p className="sub">
                    Choose OpenRouter in Model connection, then connect your
                    account. You’ll confirm the search here.
                  </p>
                  <button className="primary" onClick={connect}>
                    Set up OpenRouter <ArrowRight size={16} />
                  </button>
                </>
              )}
            </>
          )}
          {web?.status === "running" && !stale && (
            <button disabled={busy} onClick={refresh}>
              Search in progress · Refresh status
            </button>
          )}
          {web?.text && (
            <>
              <p className="sub">
                OpenRouter · {web.model} · {web.engine} ·{" "}
                {typeof web.searches === "number"
                  ? `${web.searches} search${web.searches === 1 ? "" : "es"} · `
                  : "Search count unavailable · "}
                {new Date(web.time).toLocaleString()} ·{" "}
                {web.status === "review" ? "Awaiting your review" : web.status}
              </p>
              <p>
                <b>
                  {data.knowledge.brief.brand}{" "}
                  {web.mention ? "appears" : "doesn’t appear"} by name.
                </b>{" "}
                I checked the wording only. Check the product, market and cited
                listings before relying on this answer.
              </p>
              <details open={web.status === "review"}>
                <summary>
                  Model answer and {web.sources.length} citations
                </summary>
                <AnswerText text={web.text} />
                {web.sources.map((u, i) => (
                  <a key={u} href={u} target="_blank" rel="noreferrer">
                    {i + 1}. {new URL(u).hostname} ↗
                  </a>
                ))}
              </details>
              {web.status === "review" && (
                <div>
                  <button
                    disabled={busy}
                    className="primary"
                    onClick={() => submit("accept", { run: web.id })}
                  >
                    Accept for analysis
                  </button>
                  <button
                    disabled={busy}
                    onClick={() => submit("reject", { run: web.id })}
                  >
                    Exclude result
                  </button>
                </div>
              )}
              {web.status === "accepted" && (
                <InvestigationPanel
                  report={web.investigation}
                  connected={!!handle}
                  busy={busy}
                  refresh={refresh}
                  connect={connect}
                  brand={data.knowledge.brief.brand}
                  item={data.knowledge.brief.item}
                  market={data.knowledge.brief.market}
                  run={() =>
                    submit("investigate", {
                      run: web.id,
                      approved: true,
                      retry_of: web.investigation?.id || "",
                    })
                  }
                />
              )}
              {web.status === "rejected" && (
                <p>
                  I’ll keep this out of the analysis. You can still add observed
                  answers.
                </p>
              )}
            </>
          )}
        </>
      )}
      {mode === "Observed answer" && (
        <>
          <p>
            Run the question yourself on the selected platform. I’ll count only
            the original first answer you review here. Leave the slot open if
            you have no answer.
          </p>
          <Queue
            data={data}
            id={slot}
            setId={setSlot}
            refresh={refresh}
            allowedSlots={slots.map(([id]) => id)}
          />
          {otherCapture && (
            <button onClick={() => openCapture(otherCapture)}>
              Review other platform answers
            </button>
          )}
        </>
      )}
      {mode === "Copy simulation" && (
        <>
          <p>
            I’ll check whether each version contains your exact phrase locally,
            ignoring capitalisation. This tests wording only. It cannot predict
            a ranking change.
          </p>
          <form
            key={slot}
            onSubmit={(e) => {
              e.preventDefault();
              submit(
                "simulate",
                Object.fromEntries(new FormData(e.currentTarget)),
              );
            }}
          >
            <label>
              Shopper requirement
              <input
                name="requirement"
                required
                minLength={2}
                maxLength={120}
              />
            </label>
            <label>
              Current copy
              <textarea required name="current" maxLength={1600} />
            </label>
            <label>
              Proposed copy
              <textarea required name="proposed" maxLength={1600} />
            </label>
            <button className="primary" disabled={busy}>
              Compare wording locally
            </button>
          </form>
          {copies.map((c) => (
            <details key={c.id}>
              <summary>
                “{c.requirement}” · {c.text}
              </summary>
              <p>Current · {c.current}</p>
              <p>Proposed · {c.proposed}</p>
            </details>
          ))}
        </>
      )}
      {error && (
        <p role="alert">
          {error} <button onClick={connect}>Model connection</button>
        </p>
      )}
      {(web?.status === "accepted" ||
        observed.length > 0 ||
        copies.length > 0) && (
        <button
          className="primary"
          disabled={busy}
          onClick={() => discuss(slot)}
        >
          Discuss findings <ArrowRight size={16} />
        </button>
      )}
    </section>
  );
}
