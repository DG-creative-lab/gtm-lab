import { workspaceFetch } from "./workspace";
import { useState, FormEvent } from "react";

async function readFile(file: File, limit: number) {
  if (file.size > limit * 4) throw Error("File is too large.");
  const text = await file.text();
  if (text.length > limit || !text.trim() || text.includes("\u0000"))
    throw Error("Check the file size and use UTF-8 text.");
  return text;
}
async function build(form: FormData, template: string, count: number) {
  const field = (name: string) => String(form.get(name) || "").trim();
  const name = field("name");
  if (!name) throw Error("Enter a project name.");
  if (template === "import") {
    const content = await readFile(form.get("file") as File, 300000);
    return { name, campaign: JSON.parse(content) };
  }
  if (template !== "brief") return { name, template };
  const documents = [];
  if (field("notes"))
    documents.push({
      title: "Brand policies and product facts",
      text: field("notes"),
    });
  for (const file of form.getAll("docs"))
    if (file instanceof File && file.size)
      documents.push({ title: file.name, text: await readFile(file, 12000) });
  const brief: Record<string, string> = { brand: field("brand") || name };
  for (const k of ["goal", "market", "item"]) if (field(k)) brief[k] = field(k);
  const profiles: Record<string, unknown> = {},
    plan: Record<string, unknown> = {};
  const current = {
    text: field("current"),
    supports: [] as string[],
    excludes: [] as string[],
  };
  const proposed = {
    text: field("proposed"),
    supports: [] as string[],
    excludes: [] as string[],
  };
  if (Boolean(current.text) !== Boolean(proposed.text))
    throw Error("Provide both versions of the wording.");
  for (let i = 0; i < count; i++) {
    const id = "buyer-" + (i + 1);
    profiles[id] = {
      label: field("buyer" + i) || "General shopper",
      expected: field("expected" + i) || "Unclear",
    };
    const prompt = field("prompt" + i);
    if (prompt) {
      if (!field("surface"))
        throw Error("Choose the platform for your shopper question.");
      plan["run-" + (i + 1)] = {
        case: id,
        surface: field("surface"),
        prompt,
        repeat: 1,
      };
    }
    for (const [key, version] of [
      ["before", current],
      ["after", proposed],
    ] as const) {
      const fit = field(key + i);
      if (fit === "supports" || fit === "excludes") version[fit].push(id);
    }
  }
  const url = field("url"),
    claim = field("claim");
  if (Boolean(url) !== Boolean(claim))
    throw Error("Add a source URL and the claim it supports together.");
  const sources = url
    ? [{ id: "product", label: brief.item || brief.brand, url, claim }]
    : [];
  return {
    name,
    campaign: {
      brief,
      documents,
      profiles,
      plan,
      sources,
      default_case: "buyer-1",
      ...(current.text ? { current, proposed } : {}),
    },
  };
}

export function Onboarding({
  templates,
  created,
}: {
  templates: Record<string, string>;
  created: (id: string) => Promise<void>;
}) {
  const [template, setTemplate] = useState("brief"),
    [count, setCount] = useState(1),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const payload = await build(
        new FormData(e.currentTarget),
        template,
        count,
      );
      const res = await workspaceFetch("/api/projects", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const body = await res.json();
      if (!res.ok) {
        const issue = body.detail?.[0];
        throw Error(
          issue?.msg
            ? issue.loc.slice(1).join(" / ") + " — " + issue.msg
            : "Check the campaign details and try again.",
        );
      }
      await created(body.id);
    } catch (e) {
      setError(
        e instanceof SyntaxError
          ? "Choose a valid campaign JSON file."
          : e instanceof Error
            ? e.message
            : "Could not create project.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit} className="onboard">
      <label>
        Project name
        <input
          name="name"
          autoFocus
          required
          maxLength={80}
          placeholder="Client · Campaign"
        />
      </label>
      <label>
        Starting point
        <select
          value={template}
          onChange={(e) => {
            setTemplate(e.target.value);
            setCount(1);
            setError("");
          }}
        >
          <option value="brief">New client brief</option>
          <option value="import">Import campaign JSON</option>
          {Object.entries(templates).map(([id, title]) => (
            <option key={id} value={id}>
              Example · {title}
            </option>
          ))}
        </select>
      </label>
      {template === "import" ? (
        <label>
          Campaign JSON
          <input type="file" name="file" required accept=".json" />
        </label>
      ) : template !== "brief" ? (
        <p className="sub">
          Copy the example brief and evidence plan into an independent project.
          Reviewed answers start empty.
        </p>
      ) : (
        <>
          <label>
            Objective
            <textarea
              name="goal"
              maxLength={1200}
              placeholder="What decision should this research inform?"
            />
          </label>
          <details>
            <summary>Brand, product and reference documents</summary>
            <label>
              Brand
              <input
                name="brand"
                maxLength={140}
                placeholder="Defaults to the project name"
              />
            </label>
            <label>
              Market
              <input name="market" maxLength={140} />
            </label>
            <label>
              Product
              <input name="item" maxLength={140} />
            </label>
            <label>
              Product URL
              <input name="url" type="url" placeholder="https://…" />
            </label>
            <label>
              What does this source confirm?
              <input name="claim" maxLength={2000} />
            </label>
            <label>
              Policies or product facts
              <textarea name="notes" maxLength={12000} />
            </label>
            <label>
              Reference files · TXT or Markdown
              <input
                type="file"
                multiple
                name="docs"
                accept=".txt,.md,text/plain,text/markdown"
              />
            </label>
            <p className="sub">
              Up to 8 documents and 12,000 characters in total, including pasted
              notes. Live chat sends this material to the selected provider.
              Leave out private details.
            </p>
          </details>
          <details>
            <summary>Shopper questions and wording test</summary>
            <label>
              Platform
              <input
                name="surface"
                maxLength={140}
                placeholder="Where will you ask the question?"
              />
            </label>
            <label>
              Current wording
              <textarea name="current" maxLength={2000} />
            </label>
            <label>
              Proposed wording
              <textarea name="proposed" maxLength={2000} />
            </label>
            <p className="sub">
              Record what each version explicitly says for each shopper. Leave
              unclear claims unscored.
            </p>
            {Array.from({ length: count }, (_, i) => (
              <fieldset key={i}>
                <legend>Shopper {i + 1}</legend>
                <label>
                  Shopper description
                  <input
                    name={"buyer" + i}
                    required={i > 0}
                    maxLength={140}
                    placeholder="General shopper"
                  />
                </label>
                <label>
                  Expected fit
                  <select name={"expected" + i}>
                    <option>Unclear</option>
                    <option>Fits</option>
                    <option>No fit</option>
                    <option>Ask</option>
                  </select>
                </label>
                <label>
                  Unbranded shopping question
                  <textarea name={"prompt" + i} maxLength={2000} />
                </label>
                {["before", "after"].map((key) => (
                  <label key={key}>
                    {key === "before" ? "Current" : "Proposed"} wording for this
                    shopper
                    <select name={key + i}>
                      <option value="">Unclear</option>
                      <option value="supports">Explicitly suitable</option>
                      <option value="excludes">Explicitly excluded</option>
                    </select>
                  </label>
                ))}
              </fieldset>
            ))}
            <button
              type="button"
              disabled={count >= 40}
              onClick={() => setCount(count + 1)}
            >
              + Add shopper
            </button>
            {count > 1 && (
              <button type="button" onClick={() => setCount(count - 1)}>
                Remove last shopper
              </button>
            )}
          </details>
        </>
      )}
      <p className="sub">
        This saves a snapshot. You can export it from Brief and import a revised
        copy for a new study.
      </p>
      {error && <p role="alert">{error}</p>}
      <button className="primary" disabled={busy}>
        {busy ? "Saving…" : "Create project"}
      </button>
    </form>
  );
}
