import {
  KnowledgeLibrary,
  ProductPicker,
  PinnedKnowledge,
  type Pin,
} from "./Knowledge";
import { workspaceFetch } from "../../workspace";
import { useEffect, useRef, useState } from "react";
import { ArrowRight, Upload, FileText } from "lucide-react";
import { methodFor } from "./Platforms";
import { post, type Strategy } from "../../workspace";

type Scope = Record<
  | "brand"
  | "item"
  | "market"
  | "goal"
  | "audience"
  | "behaviour"
  | "demographics"
  | "website"
  | "question"
  | "fit",
  string
> & { platforms: string[] };
type ScopeField = Exclude<keyof Scope, "platforms" | "fit">;
const QUESTION_INPUTS: ScopeField[] = ["brand", "item", "market", "behaviour"];
type Review = {
  values: Partial<Scope> & { platforms: string[] };
  questions: Record<string, string>;
  document_sources: Partial<Record<ScopeField, string>>;
  warnings: string[];
  missing: string[];
  platforms: { name: string; method: string; queue: boolean }[];
};
type Preview = { revision: string; plan: Strategy };

export function StrategyView({ plan }: { plan: Strategy }) {
  return (
    <div className="strategy">
      {plan.missing.length > 0 && (
        <p>Open questions · {plan.missing.join(" ")}</p>
      )}
      <ol>
        {plan.steps.map(([title, detail], i) => (
          <li key={title}>
            <strong>{title}</strong>
            <p>{detail}</p>
            {i === 0 && (
              <dl>
                {plan.inventory.map(([name, note]) => (
                  <div key={name}>
                    <dt>{name}</dt>
                    <dd>{note}</dd>
                  </div>
                ))}
              </dl>
            )}
            {i === 2 && (
              <>
                <dl>
                  {plan.tracks.map((t) => (
                    <div key={t.name}>
                      <dt>{t.name}</dt>
                      <dd>
                        {t.hypothesis}
                        <br />
                        {t.method}
                      </dd>
                    </div>
                  ))}
                </dl>
                {plan.question && <blockquote>{plan.question}</blockquote>}
                <p>
                  {plan.slots
                    ? plan.slots +
                      " manual review " +
                      (plan.slots === 1 ? "slot" : "slots") +
                      " in the queue."
                    : "No manual reviews scheduled."}{" "}
                  {plan.outcome}
                </p>
              </>
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}
async function request<T>(path: string, body?: unknown): Promise<T> {
  const url = "/api/planning/" + path;
  const response = await (body ? post(url, body) : workspaceFetch(url));
  const data = await response.json();
  if (!response.ok) {
    const error = data.detail;
    throw Error(
      typeof error === "string"
        ? error
        : [error?.[0]?.loc?.slice(2).join(" "), error?.[0]?.msg]
            .filter(Boolean)
            .join(" · ") || "Check the brief and try again.",
    );
  }
  return data;
}
export function Planner({
  initial,
  platform,
  example,
  created,
  manual,
}: {
  initial: string;
  platform?: string;
  example: boolean;
  created: (id: string) => Promise<void>;
  manual: () => void;
}) {
  const [text, setText] = useState(initial);
  const [pin, select] = useState<Pin>();
  const [manage, setManage] = useState(false);
  const [notes, setNotes] = useState("");
  const [review, setReview] = useState<Review>();
  const [scope, setScope] = useState<Review["values"]>({ platforms: [] });
  const [generatedQuestion, setGeneratedQuestion] = useState(false);
  const [name, setName] = useState("");
  const [preview, setPreview] = useState<Preview>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const step = preview ? 3 : review ? 2 : 1;
  useEffect(() => {
    heading.current?.closest("dialog")?.scrollTo(0, 0);
    heading.current?.focus({ preventScroll: true });
  }, [step]);
  async function act(run: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await run();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Please try again.");
    } finally {
      setBusy(false);
    }
  }
  function sample() {
    select(undefined);
    return act(async () =>
      setText((await request<{ text: string }>("example")).text),
    );
  }
  useEffect(() => {
    if (example) void sample();
  }, [example]);
  function updateScope(draft: Review["values"], changed: ScopeField[]) {
    const outdated =
      generatedQuestion && changed.some((key) => QUESTION_INPUTS.includes(key));
    setScope(outdated ? { ...draft, question: "" } : draft);
    if (outdated || changed.includes("question")) setGeneratedQuestion(false);
  }
  async function next() {
    const intake = {
      text,
      ...(pin
        ? { selection: { id: pin.id, version: pin.version, sku: pin.sku } }
        : {}),
      documents: notes.trim() ? [{ title: "Client notes", text: notes }] : [],
    };
    if (!review) {
      const r = await request<Review>("clarify", intake);
      setReview(r);
      setGeneratedQuestion(false);
      setScope(platform ? { ...r.values, platforms: [platform] } : r.values);
      setName(
        [r.values.brand, r.values.item, r.values.market]
          .filter(Boolean)
          .join(" · ")
          .slice(0, 80),
      );
      return;
    }
    const proposal = { name, intake, scope };
    if (!preview) {
      if (intake.documents.length) {
        const checked = await request<
          Pick<Review, "document_sources" | "warnings">
        >("clarify", {
          ...intake,
          scope: Object.fromEntries(
            Object.entries(scope).filter(
              ([key, value]) =>
                key in review.questions && typeof value === "string",
            ),
          ),
        });
        const document_sources = { ...review.document_sources };
        const fields = Object.keys(document_sources) as ScopeField[];
        const draft = { ...scope };
        const cleared = fields.filter((key) => !checked.document_sources[key]);
        for (const key of cleared) {
          delete document_sources[key];
          delete draft[key];
        }
        setReview({ ...review, document_sources, warnings: checked.warnings });
        if (cleared.length) {
          updateScope(draft, cleared);
          setError(
            "Confirm the cleared fields for the revised scope before previewing.",
          );
          return;
        }
      }
      setPreview(await request<Preview>("preview", proposal));
      return;
    }
    const result = await request<{ id: string }>("approve", {
      ...proposal,
      approved: true,
      revision: preview.revision,
    });
    await created(result.id);
  }
  function field(k: ScopeField, label?: string, limit = 140, optional = false) {
    const props = {
      required: !optional,
      maxLength: limit,
      value: scope[k] || "",
      disabled: busy,
      onChange: (
        e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>,
      ) => {
        updateScope({ ...scope, [k]: e.target.value }, [k]);
        if (review?.document_sources[k]) {
          const document_sources = { ...review.document_sources };
          delete document_sources[k];
          setReview({ ...review, document_sources });
        }
      },
    };
    return (
      <label>
        {label || review?.questions[k]}
        {review?.document_sources[k] && (
          <span className="optional">
            {" "}
            · Suggested by {review.document_sources[k]}
          </span>
        )}
        {optional && <span className="optional"> · Optional</span>}
        {limit >= 800 ? <textarea rows={3} {...props} /> : <input {...props} />}
      </label>
    );
  }
  if (manage) return <KnowledgeLibrary back={() => setManage(false)} />;
  return (
    <form
      className="planner"
      onSubmit={(e) => {
        e.preventDefault();
        if (!busy) void act(next);
      }}
    >
      <div className="progress">
        {["Brief", "Scope", "Plan"].map((s, i) => (
          <span key={s} aria-current={step === i + 1 ? "step" : undefined}>
            {i + 1} · {s}
          </span>
        ))}
      </div>
      <h3 tabIndex={-1} ref={heading}>
        {preview
          ? "Review the campaign plan"
          : review
            ? "Confirm the scope"
            : "What do you want to find out?"}
      </h3>
      {review?.warnings.map((warning) => (
        <p className="sub" key={warning}>
          {warning}
        </p>
      ))}
      {preview ? (
        <>
          <strong>{name}</strong>
          <p>{preview.plan.goal}</p>
          <p className="sub">
            {scope.demographics || "No demographic restrictions specified"} ·
            Expected fit · {scope.fit || "Unclear"}
          </p>
          {pin && <PinnedKnowledge pin={pin} />}
          <StrategyView plan={preview.plan} />
          <p>
            After approval, open the project brief to choose how to gather
            evidence. Setup runs no searches. You decide whether to change a
            listing.
          </p>
        </>
      ) : review ? (
        <>
          <p className="sub">
            {review.missing.length
              ? "Fill in the gaps and check the suggested answers."
              : "Check the suggested answers before planning."}{" "}
            Your edits take precedence over the original brief.{" "}
            {review.missing.length > 0 && (
              <>
                <br />
                Missing at intake ·{" "}
                {review.missing
                  .map((k) => (k === "item" ? "product" : k))
                  .join(", ")}
              </>
            )}
          </p>
          {Object.keys(review.document_sources).length > 0 && (
            <p className="sub">
              Check the suggested values. Public research can share the approved
              brand, product and market. You approve each paid run separately.
            </p>
          )}
          <label>
            Project name
            <input
              required
              maxLength={80}
              disabled={busy}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
          <div className="pair">
            {field("brand")}
            {field("market")}
          </div>
          {field("item")}
          {field("goal", undefined, 2000)}
          {field("audience")}
          {field("behaviour", undefined, 2000)}
          {field("demographics", undefined, 140, true)}
          {field("website", "Brand or product page", 500, true)}
          <fieldset disabled={busy}>
            <legend>{review.questions.platforms}</legend>
            {review.platforms.map((p) => (
              <label key={p.name} className="surface">
                <input
                  type="checkbox"
                  checked={scope.platforms.includes(p.name)}
                  onChange={(e) =>
                    setScope({
                      ...scope,
                      platforms: e.target.checked
                        ? [...scope.platforms, p.name]
                        : scope.platforms.filter((x) => x !== p.name),
                    })
                  }
                />
                {p.name}
                <span>{methodFor(p.name)}</span>
              </label>
            ))}
          </fieldset>
          <p className="sub">
            Select the platforms to study. Approval prepares questions locally.
            Dots and Google AI Overviews stay separate from planned reviews. Add
            an unbranded question to enable evidence collection for ChatGPT
            Search, Meta Muse or Google AI Mode.
          </p>
          {field(
            "question",
            "First shopper question, without the brand",
            800,
            true,
          )}
          {scope.item && scope.market && !scope.question?.trim() && (
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                const brand = scope.brand?.trim();
                const product = brand
                  ? (scope.item || "")
                      .replace(
                        new RegExp(
                          brand.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"),
                          "gi",
                        ),
                        "",
                      )
                      .trim()
                  : scope.item;
                setScope({
                  ...scope,
                  question:
                    "Which " +
                    (product || "products") +
                    " would you recommend in " +
                    scope.market +
                    "?" +
                    (scope.behaviour
                      ? " My priorities are " +
                        scope.behaviour.replace(/[.?!]+$/, "") +
                        "."
                      : ""),
                });
                setGeneratedQuestion(true);
              }}
            >
              Suggest a shopper question
            </button>
          )}
          <label>
            Expected product fit
            <select
              disabled={busy}
              value={scope.fit || "Unclear"}
              onChange={(e) => setScope({ ...scope, fit: e.target.value })}
            >
              {["Unclear", "Fits", "Ask", "No fit"].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
          <p className="sub">
            Leave fit unclear until you verify the product. A question adds one
            pilot slot per manual platform. Separate studies stay in the plan.
          </p>
        </>
      ) : (
        <>
          <p className="sub">
            Start with a question or a campaign brief. We’ll check the scope
            together before creating a project.
          </p>
          <ProductPicker
            pin={pin}
            disabled={busy}
            select={select}
            manage={() => {
              select(undefined);
              setManage(true);
            }}
          />
          {pin && (
            <p className="sub">
              Approval saves a copy of the selected knowledge. Live analyst chat
              can share it with your provider. Public product research uses the
              approved brand, product and market.
            </p>
          )}
          <textarea
            aria-label="Campaign brief or question"
            required
            maxLength={12000}
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={text.length > 300 ? 10 : 5}
            disabled={busy}
            placeholder="Which product, market and shopper should we investigate?"
          />
          <details>
            <summary>Client notes · Optional</summary>
            <p className="sub">
              Paste product or audience notes for this project. Use one field
              per line, such as “Product: Travel kettle”. You can review
              suggestions before approval. Live analyst chat can share these
              notes with your provider. Leave out secrets and personal details.
            </p>
            <textarea
              aria-label="Client notes"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              rows={5}
              disabled={busy}
              maxLength={12000}
            />
            <p className="sub">
              {text.length + notes.length} of 12,000 characters across both
              fields
            </p>
          </details>
          <input
            type="file"
            hidden
            ref={file}
            accept=".md,.txt"
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (f)
                void act(async () => {
                  if (!/\.(md|txt)$/i.test(f.name) || f.size > 48000)
                    throw Error(
                      "Choose a text or Markdown brief of up to 12,000 characters.",
                    );
                  const contents = new TextDecoder("utf-8", {
                    fatal: true,
                  }).decode(await f.arrayBuffer());
                  if (!contents.trim() || contents.length > 12000)
                    throw Error("Use a brief of 1 to 12,000 characters.");
                  setText(contents);
                });
            }}
          />
          <div className="choices">
            <button
              type="button"
              disabled={busy}
              onClick={() => file.current?.click()}
            >
              <Upload />
              Upload .txt or .md
            </button>
            <button type="button" disabled={busy} onClick={sample}>
              <FileText />
              Try the Grind brief
            </button>
          </div>
          <p className="sub">
            Up to 12,000 characters. Setup uses local rules. Keep personal data
            and credentials out of the brief.
          </p>
        </>
      )}
      <div className="planActions">
        {error && <div role="alert">{error}</div>}
        {step === 1 ? (
          <button type="button" disabled={busy} onClick={manual}>
            Advanced setup / JSON
          </button>
        ) : (
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setError("");
              if (preview) setPreview(undefined);
              else setReview(undefined);
            }}
          >
            {preview ? "Edit scope" : "Back to brief"}
          </button>
        )}
        <button
          className="primary"
          disabled={
            busy || !text.trim() || (!!review && !scope.platforms.length)
          }
        >
          {preview
            ? "Approve & create project"
            : review
              ? "Preview plan"
              : "Review scope"}
          <ArrowRight />
        </button>
      </div>
    </form>
  );
}
