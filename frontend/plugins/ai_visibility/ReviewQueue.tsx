import { FormEvent, useState } from "react";
import { Workspace, post } from "../../workspace";
import { labels, reviewOptions } from "./study";
export function Queue({
  data,
  id,
  setId,
  refresh,
  allowedSlots,
}: {
  data: Workspace;
  id: string;
  setId: (id: string) => void;
  refresh: () => Promise<void>;
  allowedSlots?: string[];
}) {
  const [message, setMessage] = useState(""),
    [busy, setBusy] = useState(false);
  const row = data.plan[id],
    entry = data.entries.find((x) => x.slot === id);
  async function copyPrompt() {
    try {
      await navigator.clipboard.writeText(row.prompt);
      setMessage("Question copied.");
    } catch {
      setMessage("Select and copy the question above.");
    }
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setMessage("");
    setBusy(true);
    const form = new FormData(e.currentTarget);
    try {
      const result = await post("/api/review?project=" + data.project.id, {
        slot: id,
        prompt: row.prompt,
        text: form.get("answer"),
        observed_at: new Date(String(form.get("date"))).toISOString(),
        setup: form.get("setup"),
        review: {
          label: form.get("label"),
          source: form.get("url") || null,
          note: form.get("note"),
        },
      });
      if (!result.ok)
        throw Error(
          "Check the date, URL and shopper label. Reviewed slots cannot be replaced.",
        );
      await refresh();
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section>
      <h2>Review a capture</h2>
      <select
        aria-label="Planned observation"
        value={id}
        disabled={busy}
        onChange={(e) => {
          setMessage("");
          setId(e.target.value);
        }}
      >
        {(allowedSlots || Object.keys(data.plan)).map((key) => {
          const r = data.plan[key];
          return (
            <option key={key} value={key}>
              {data.entries.some((x) => x.slot === key) ? "✓ " : ""}
              {key} · {r.surface} · {data.campaign.profiles[r.case].label} ·{" "}
              {r.repeat}
            </option>
          );
        })}
      </select>
      <p className="prompt">{row.prompt}</p>
      {entry ? (
        <>
          <b>Reviewed · {labels[entry.review.label]}</b>
          <p>{entry.text}</p>
          <p>{entry.review.note}</p>
          <p>{entry.review.source}</p>
          <p className="sub">
            {entry.observed_at} · {entry.setup}
          </p>
        </>
      ) : (
        <form key={id} onSubmit={submit}>
          <button type="button" onClick={copyPrompt}>
            Copy question
          </button>
          <p role="status">{message}</p>
          <p className="sub">
            Use the exact question above in {row.surface}. Only record a real,
            redacted first answer. Keep personal history and account details
            out.
          </p>
          <label>
            Answer
            <textarea name="answer" required maxLength={32000} />
          </label>
          <label>
            Observed at · local time
            <input name="date" type="datetime-local" required />
          </label>
          <label>
            Market, session and settings
            <input
              name="setup"
              placeholder="Market · new chat · personalisation unknown"
              required
            />
          </label>
          <label>
            {data.knowledge.brief.brand} in the first three options
            <select name="label" required defaultValue="">
              <option value="" disabled>
                Choose a finding
              </option>
              {reviewOptions(data.campaign.profiles[row.case]).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label>
            Product URL · required for fit judgements
            <input name="url" type="url" />
          </label>
          <label>
            {data.campaign.review_hint}
            <input name="note" required />
          </label>
          <label>
            <input type="checkbox" required /> I checked this answer against the
            original. This slot will lock.
          </label>

          <button disabled={busy} className="main">
            Save reviewed capture
          </button>
        </form>
      )}
    </section>
  );
}
