import {
  ModelChooser,
  useConnectionCleanup,
  type ModelConnection,
} from "./ModelChooser";
import { pageToken, workspaceFetch } from "./workspace";
import {
  SuggestedProcedure,
  Checklist,
} from "./plugins/ai_visibility/Procedures";
import { VariantProbe } from "./plugins/ai_visibility/VariantProbe";
import { Reassessment } from "./plugins/ai_visibility/Reassessment";
import { Replication } from "./plugins/ai_visibility/Replication";
import { Recommendations } from "./plugins/ai_visibility/Recommendations";
import { Platforms } from "./plugins/ai_visibility/Platforms";
import Lead, {
  EvidenceScope,
  casePrompt,
  leadLocation,
} from "./plugins/ai_visibility/Lead";
import {
  ProgrammeReport,
  RunOptions,
  ResearchCheckpoint,
} from "./plugins/ai_visibility/Programme";
import { Agenda, type FollowUp } from "./plugins/ai_visibility/Objectives";
import {
  AutonomousTrace,
  researchLabels,
} from "./plugins/ai_visibility/Autonomous";
import { CampaignTrace } from "./plugins/ai_visibility/Orchestration";
import { Decision } from "./plugins/ai_visibility/Decision";
import { Interventions } from "./plugins/ai_visibility/Interventions";
import { Candidates } from "./plugins/ai_visibility/Candidates";
import { Validation } from "./plugins/ai_visibility/Validation";
import { Retrieval } from "./plugins/ai_visibility/Retrieval";
import { ShopperIntent } from "./plugins/ai_visibility/ShopperIntent";
import { Discoverability } from "./plugins/ai_visibility/Discoverability";
import { Protocols } from "./plugins/ai_visibility/Protocols";
import { Merchant } from "./plugins/ai_visibility/Merchant";
import { Competition } from "./plugins/ai_visibility/Competition";
import { Campaign, downloadCampaign } from "./campaign";
import { Investigation, Mark, Prose, TurnChecks } from "./Investigation";
import type { EvidenceQuestion, Feedback } from "./workspace";
import { Workspace, Run, Route, post, ModelCall } from "./workspace";
import { suggestions, shopperFor } from "./plugins/ai_visibility/study";
import {
  CampaignEvidence,
  supportsEvidence,
} from "./plugins/ai_visibility/CampaignEvidence";
import { Queue } from "./plugins/ai_visibility/ReviewQueue";
import {
  Findings,
  Evidence,
  Sources,
} from "./plugins/ai_visibility/visualisations/Reports";
import {
  KnowledgeLibrary,
  PinnedKnowledge,
} from "./plugins/ai_visibility/Knowledge";
import { Planner, StrategyView } from "./plugins/ai_visibility/Planner";
import { Discovery } from "./plugins/ai_visibility/Discovery";
import { Onboarding } from "./Onboarding";
import { createRoot } from "react-dom/client";
import { lazy, Suspense, useState, useEffect, useRef, ReactNode } from "react";
import "@fontsource-variable/inter";
import "./style.css";
import {
  PanelLeft,
  ScanSearch,
  SquarePen,
  Search,
  Blocks,
  Folder,
  FolderPlus,
  ChevronDown,
  ChevronRight,
  ChevronsUpDown,
  ArrowUp,
  ArrowUpRight,
  FileText,
  ScanEye,
  SlidersHorizontal,
  Check,
  X,
  KeyRound,
  Moon,
  Sun,
  ClipboardList,
  Scale,
  Store,
  Network,
  ListOrdered,
  TextSearch,
  GitCompare,
  ChartNoAxesCombined,
  ListChecks,
  ListFilter,
  ArrowLeft,
  Plus,
  Copy,
  BookOpen,
  FlaskConical,
} from "lucide-react";
type WorkspaceView = { project: string; thread: string };
type ProcedureChoice = import("./workspace").ProcedureChoice;
type TurnRequest = Run["question"] & {
  route: Route;
  mode:
    | "chat"
    | "guided"
    | "platform"
    | "autonomous"
    | "research"
    | "selection"
    | "objectives"
    | "programme"
    | "resume";
  agenda_id?: string;
  page_limit?: number;
  evidence_snapshot?: string;
  platform?: string;
  scenario?: string;
};
type ProcedurePick = Run["question"] & {
  procedure_digest: string;
  mode: "chat" | "autonomous";
};
function pickFor(request?: TurnRequest): ProcedurePick | undefined {
  if (
    request?.procedure_digest &&
    (request.mode === "chat" || request.mode === "autonomous")
  )
    return {
      ...request,
      procedure_digest: request.procedure_digest,
      mode: request.mode,
    };
}

type FailedQuestion = {
  request: TurnRequest;
  operation: string;
  error: string;
  needsFreshRun: boolean;
  confirmPaid?: boolean;
};

function chatKey(project: string, thread: string) {
  return project + "/" + thread;
}

function agendaUnavailable(run: Run, history: Run[]) {
  let parent = run.result?.report?.programme?.parent;
  if (!parent) return !!run.result?.report?.programme;
  const seen = new Set<string>();
  while (parent) {
    if (seen.has(parent)) return true;
    seen.add(parent);
    const ancestor = history.find((candidate) => candidate.id === parent);
    if (
      !ancestor ||
      ancestor.feedback?.verdict === "revise" ||
      !ancestor.result
    )
      return true;
    if (ancestor.result.autonomy?.mode === "objectives") return false;
    parent = ancestor.result.autonomy?.scope?.parent;
    if (!parent) return true;
  }
  return true;
}

const Responses = lazy(() =>
  import("./plugins/ai_visibility/Responses").then((m) => ({
    default: m.Responses,
  })),
);
const Diagnosis = lazy(() =>
  import("./plugins/ai_visibility/Diagnosis").then((m) => ({
    default: m.Diagnosis,
  })),
);
const Occasions = lazy(() => import("./plugins/ai_visibility/Occasions"));
const ContentExperiment = lazy(
  () => import("./plugins/ai_visibility/ContentExperiment"),
);
const VariantCitations = lazy(
  () => import("./plugins/ai_visibility/VariantCitations"),
);
const CommercialImpact = lazy(
  () => import("./plugins/ai_visibility/CommercialImpact"),
);
const BlendRepair = lazy(() => import("./plugins/ai_visibility/BlendRepair"));
const EvaluationHub =
  import.meta.env.MODE === "pilot"
    ? null
    : lazy(() => import("./EvaluationHub"));
type Page =
  | "AI platforms"
  | "Visibility scan"
  | "Evaluation"
  | "Chat"
  | "Digital coverage"
  | "Candidates"
  | "Validation"
  | "Campaign decision"
  | "Intervention impact"
  | "Retrieval simulation"
  | "Shopper intent"
  | "Discoverability"
  | "Commerce protocols"
  | "Merchant readiness"
  | "Competitors"
  | "Product matching"
  | "Plugins"
  | "Evidence"
  | "Capture queue"
  | "Project brief";
type Modal =
  | "Settings"
  | "New project"
  | "Search chats"
  | "Context"
  | "Model"
  | "Projects"
  | "Knowledge base"
  | "None";
const routeLabels: Record<Route, string> = {
  offline: "Offline",
  personal: "OpenAI",
  openai: "OpenAI · BYOK",
  openrouter: "OpenRouter",
};
const evidenceDiscussion =
  "Inspect the campaign evidence for the selected question. Separate observed answers, web experiments and copy simulations. What should I check next?";
function Answer({
  chooseProcedure,
  teach,
  experiments,
  citations,
  impact,
  repair,
  save,
  tools,
  run,
  show,
  openEvidence,
  showRecord,
  campaign,
  decision,
  matchProducts,
  follow,
  prepare,
  checkpoint,
  recover,
  discard,
  stale,
  currentComparison,
  refreshComparison,
  comparisonRefresh,
  retryComparisonWorkspace,
  model,
}: {
  tools: Record<string, string>;
  run: Run;
  chooseProcedure?: (choice: ProcedureChoice) => void;
  teach?: () => void;
  save: (verdict: Feedback["verdict"], lesson: string | null) => Promise<void>;
  show: (id: string) => void;
  openEvidence?: () => void;
  showRecord: (slot: string) => void;
  campaign: Campaign;
  decision?: () => void;
  matchProducts?: () => void;
  follow?: FollowUp;
  prepare?: (pages: number, snapshot?: string) => void;
  checkpoint?: Workspace["continuation"];
  recover?: () => void;
  discard?: () => Promise<void>;
  stale: boolean;
  currentComparison?: Workspace["comparison"];
  refreshComparison?: () => void;
  comparisonRefresh?: "pending" | "failed";
  retryComparisonWorkspace?: () => void;
  model: Workspace["model"];
  repair?: () => void;
  impact?: () => void;
  citations?: () => void;
  experiments?: import("./plugins/ai_visibility/ContentExperiment").Actions;
}) {
  const [copied, setCopied] = useState(false);
  const r = run.result,
    a = r?.report,
    q = run.question;
  const guided = r?.plugin?.startsWith("guided-case-");
  const shortlist = guided
    ? (r?.events.find((e) => e.tool === "case_shortlists")?.result ??
      (a?.shortlists || a?.queries ? a : undefined))
    : undefined;
  const decisionEvidence = guided
    ? r?.events.find((e) => e.tool === "case_decision")?.result
    : undefined;
  const matches = guided
    ? [
        ...new Set([
          ...(decisionEvidence?.matches ?? []),
          ...(a?.shortlists || a?.queries ? [] : (a?.matches ?? [])),
        ]),
      ]
    : a?.matches;
  const ruleCheck = r?.evaluation?.output;
  const comparisonEvents =
    r?.events.filter((event) => event.tool === "compare_recommendations") ?? [];
  const comparisons = [
    ...(a?.comparison ? [a.comparison] : []),
    ...comparisonEvents.map((event) => event.result.comparison),
  ];
  const comparisonStale = comparisons.some(
    (comparison) =>
      !!comparisonRefresh ||
      !comparison?.snapshot ||
      comparison.snapshot !== currentComparison?.snapshot,
  );
  const workflow =
    a?.workflow ??
    r?.events.find((e) => e.tool === "orchestrate_campaign")?.result.workflow;
  const recorded = r?.model;
  const label =
    recorded === model.openai || recorded === model.openrouter
      ? model.name
      : recorded === "gpt-5.4-mini-2026-03-17" ||
          recorded === "openai/gpt-5.4-mini"
        ? "GPT-5.4 mini"
        : recorded;
  return (
    <article id={"turn-" + run.id}>
      <div className="bubble">{q.text}</div>
      <div className="kicker">
        <Mark /> DEPT®{" "}
        <span>
          {r?.origin === "model"
            ? label || "Model"
            : r?.origin || "Interrupted"}
          {r?.route &&
            ["openai", "openrouter"].includes(r.route) &&
            " · " + routeLabels[r.route]}
          {r?.plugin?.startsWith("platform-v1/")
            ? " · " + r.plugin.split("/")[1]
            : guided
              ? " · Guided case"
              : r?.autonomy?.mode === "selection"
                ? " · Retail identity"
                : r?.autonomy?.mode === "research"
                  ? " · Public HTML"
                  : campaign.profiles[q.case] &&
                    " · " + campaign.profiles[q.case].label}
        </span>
      </div>
      <Investigation calls={r?.calls} expanded={q.view === "analyst"} />
      {r?.procedure_match === "fallback" && (
        <p>
          Semantic matching is unavailable. Only keywords and explicit
          exclusions were checked.
        </p>
      )}
      {r?.procedure_match === "exception" && (
        <p>This looks like an exception. No procedure was loaded.</p>
      )}
      {r?.procedure && (
        <div className="catalogueEntry">
          <b>{r.checklist ? "Operator checklist" : "Workspace guidance"}</b> ·{" "}
          {r.procedure.title} · v{r.procedure.revision} ·{" "}
          {r.procedure.sku || "All products"}
          {r.procedure.owner_team && (
            <span> · Responsible team · {r.procedure.owner_team}</span>
          )}
          {r.procedure_match === "semantic" && (
            <span> · Matched by meaning</span>
          )}
          {r.procedure_match === "selected" && <span> · Selected by you</span>}
          {r.checklist && (
            <details>
              <summary>Review steps · offline mode</summary>
              <Checklist draft={r.checklist} />
            </details>
          )}
        </div>
      )}
      {r?.proposal && campaign.library && (
        <SuggestedProcedure
          pin={campaign.library}
          proposal={r.proposal}
          source={run.id}
        />
      )}

      {checkpoint && (
        <ResearchCheckpoint
          data={checkpoint}
          prepare={prepare}
          recover={recover}
          discard={discard}
        />
      )}
      {a ? (
        <>
          {comparisonStale ? (
            <div role="status">
              <p>
                {comparisonRefresh === "pending"
                  ? "Checking current project evidence. Suggested checks and copying are unavailable."
                  : comparisonRefresh === "failed"
                    ? "Couldn’t refresh project evidence. Suggested checks and copying remain unavailable."
                    : "This historical comparison may not reflect current project evidence. Its suggested checks are hidden."}
              </p>
              {comparisonRefresh === "failed" && retryComparisonWorkspace && (
                <button onClick={retryComparisonWorkspace}>
                  Retry workspace refresh
                </button>
              )}
              {!comparisonRefresh && refreshComparison && (
                <button onClick={refreshComparison}>
                  Run current comparison
                </button>
              )}
              {!a.comparison && (
                <>
                  <h2>{a.title}</h2>
                  <p className="response">{a.answer}</p>
                </>
              )}
            </div>
          ) : a.comparison ? (
            <>
              <p className="response">{a.answer}</p>
              {r?.commentary && (
                <details>
                  <summary>Model interpretation</summary>
                  <Prose text={r.commentary} />
                </details>
              )}
            </>
          ) : r?.commentary ? (
            <>
              {guided && ruleCheck?.action && ruleCheck.state === "screened" ? (
                <>
                  <h2>{decisionEvidence?.title}</h2>
                  <p>{ruleCheck.action}</p>
                </>
              ) : (
                guided &&
                (ruleCheck?.rules || decisionEvidence) && (
                  <div className="decisionWarning" role="note">
                    {!!ruleCheck?.notes.length && (
                      <>
                        <strong>Check this recommendation before acting</strong>
                        {ruleCheck.notes.map((note) => (
                          <p key={note}>{note}</p>
                        ))}
                      </>
                    )}
                    {ruleCheck?.action && <p>{ruleCheck.action}</p>}
                    <b>Agreed staging rule</b>
                    {ruleCheck?.rules ? (
                      <>
                        <p>{ruleCheck.rules.setup}</p>
                        <p>{ruleCheck.rules.stop}</p>
                        <p>{ruleCheck.rules.review}</p>
                      </>
                    ) : (
                      <p>{decisionEvidence?.answer}</p>
                    )}
                  </div>
                )
              )}
              <Prose text={r.commentary} />
              {guided &&
                ruleCheck?.action &&
                ruleCheck.rules &&
                ruleCheck.state === "screened" && (
                  <details className="guidedSources">
                    <summary>How to run the six staging checks</summary>
                    <p>{ruleCheck.rules.setup}</p>
                    <p>{ruleCheck.rules.stop}</p>
                    <p>{ruleCheck.rules.review}</p>
                  </details>
                )}
            </>
          ) : (
            <>
              <h2>{a.title}</h2>
              <p className="response">
                {a.programme && stale
                  ? "The source agenda or project evidence changed. Refresh research priorities before using this report."
                  : a.answer}
              </p>
            </>
          )}
          {shortlist?.shortlists ? (
            <details className="guidedSources">
              <summary>
                View {shortlist.shortlists.length} shopper answers
              </summary>
              {shortlist.shortlists.map(({ label, prompt, products }) => (
                <div key={label}>
                  <b>{label}</b>
                  <p>{prompt}</p>
                  <p>{products.join(" → ")}</p>
                </div>
              ))}
            </details>
          ) : (
            shortlist?.queries && (
              <details className="guidedSources">
                <summary>View recorded shortlists and questions</summary>
                {shortlist.matches?.map((line) => (
                  <p key={line}>{line}</p>
                ))}
                <b>Original questions</b>
                {Object.entries(shortlist.queries).map(([label, prompt]) => (
                  <div key={label}>
                    <b>{label}</b>
                    <p>{prompt}</p>
                  </div>
                ))}
              </details>
            )
          )}
          {a.agenda &&
            !stale &&
            prepare &&
            run.feedback?.verdict !== "revise" && (
              <RunOptions agenda={a.agenda} prepare={prepare} />
            )}
          {a.programme && (
            <ProgrammeReport
              data={a.programme}
              stale={stale}
              refresh={follow ? () => follow("refresh") : undefined}
            />
          )}
          {a.agenda && <Agenda report={a} follow={follow} stale={stale} />}
          {workflow && (
            <CampaignTrace
              data={workflow}
              show={show}
              showRecord={showRecord}
              decision={decision}
            />
          )}
          {a.slot && (r?.commentary || a.prompt) && (
            <p className="prompt">{a.prompt || a.answer}</p>
          )}
          {a.replication && <Replication data={a.replication} />}
          {a.diagnosis && (
            <Suspense fallback={<p role="status">Loading diagnosis…</p>}>
              <Diagnosis data={a.diagnosis} repair={repair} />
            </Suspense>
          )}
          {a.repair && (
            <Suspense fallback={<p role="status">Loading local repair…</p>}>
              <BlendRepair data={a.repair} impact={impact} />
            </Suspense>
          )}
          {a.impact && (
            <Suspense
              fallback={<p role="status">Loading commercial impact…</p>}
            >
              <CommercialImpact data={a.impact} citations={citations} />
            </Suspense>
          )}
          {a.citations && (
            <Suspense
              fallback={<p role="status">Loading variant citations…</p>}
            >
              <VariantCitations
                data={a.citations}
                experiment={experiments?.ask}
              />
            </Suspense>
          )}
          {a.occasions && (
            <Suspense
              fallback={<p role="status">Loading shopper occasions…</p>}
            >
              <Occasions data={a.occasions} />
            </Suspense>
          )}
          {a.contentExperiment && (
            <Suspense fallback={<p role="status">Loading content tests…</p>}>
              <ContentExperiment
                data={a.contentExperiment}
                actions={experiments}
              />
            </Suspense>
          )}
          {a.probe && <VariantProbe data={a.probe} />}
          {a.reassessment && <Reassessment data={a.reassessment} />}
          {a.comparison && (
            <Recommendations
              data={a.comparison}
              historical={comparisonStale}
              unconfirmed={!!comparisonRefresh}
            />
          )}
          {matches?.map((line, i) => (
            <p key={i}>{line}</p>
          ))}
          {a.candidates && (
            <Candidates
              data={a.candidates}
              show={show}
              showRecord={showRecord}
            />
          )}
          {a.validation && (
            <Validation
              data={a.validation}
              show={show}
              showRecord={showRecord}
            />
          )}
          {a.simulation && (
            <Retrieval data={a.simulation} showRecord={showRecord} />
          )}
          {a.intent && <ShopperIntent data={a.intent} />}
          {a.experiment && (
            <Discoverability data={a.experiment} showRecord={showRecord} />
          )}
          {a.protocols && <Protocols data={a.protocols} />}
          {a.merchant && <Merchant data={a.merchant} />}
          {a.competition && (
            <Competition
              data={a.competition}
              compact
              ideas={a.title === "Testable hypotheses"}
              showRecord={showRecord}
            />
          )}
          {a.strategy && <StrategyView plan={a.strategy} />}
          {!guided &&
            a.queries &&
            Object.entries(a.queries).map(([label, q]) => (
              <p key={label}>
                <strong>{label}</strong> · {q}
              </p>
            ))}
          {a.campaign_evidence && openEvidence && (
            <button onClick={openEvidence}>Open campaign evidence →</button>
          )}
          {a.response_task && (
            <button onClick={() => show(a.response_task!)}>
              Open generated questions →
            </button>
          )}
          <Findings a={a} campaign={campaign} />
          {a.slot && (
            <>
              <p className="sub">{a.setup}</p>
              <button onClick={() => show(a.slot!)}>
                Review this answer →
              </button>
            </>
          )}
          {a.brief &&
            Object.entries(a.brief).map(([k, v]) => (
              <p key={k}>
                <b>{k} </b>
                {v}
              </p>
            ))}
          {a.sources?.length ? (
            <details open={q.view === "analyst"}>
              <summary>Product evidence · {a.sources.length}</summary>
              <Sources items={a.sources} />
            </details>
          ) : null}
        </>
      ) : (
        <p>
          {r?.message ||
            "This operation is unfinished. Refresh to check its status."}
        </p>
      )}
      {r?.procedure_choices && (
        <div className="catalogueEntry">
          {r.procedure_choices.map((choice) => (
            <button
              type="button"
              disabled={!chooseProcedure}
              key={choice.digest}
              onClick={() => chooseProcedure?.(choice)}
            >
              {choice.title} · {choice.task} · v{choice.revision}
            </button>
          ))}
          <p>
            Choose a procedure to put your question back in the message box.
            Review it before sending.
          </p>
        </div>
      )}
      {r?.autonomy && (
        <AutonomousTrace
          data={r.autonomy}
          events={r.events}
          tools={tools}
          report={a}
          decision={decision}
          show={show}
          showRecord={showRecord}
        />
      )}
      {r?.autonomy?.mode === "selection" && a && matchProducts && (
        <button onClick={matchProducts}>
          Review in Product matching <ArrowUpRight />
        </button>
      )}
      <TurnChecks run={run} save={save} />
      {teach && run.feedback?.verdict === "revise" && (
        <div className="catalogueEntry">
          <p>Does your team have a repeatable check for this situation?</p>
          <button className="teachMethod" onClick={teach}>
            Draft a procedure from your correction
          </button>
        </div>
      )}
      <details className="activity" open={q.view === "analyst"}>
        <summary>
          {r?.skills?.length
            ? `Activity · ${r.skills.length} skill${r.skills.length === 1 ? "" : "s"} · ${r.events.length} tool call${r.events.length === 1 ? "" : "s"}`
            : `Tool activity · ${r?.events.length ?? 0}`}
        </summary>
        {!!r?.skills?.length && (
          <div className="skillLog">
            <h4>
              <BookOpen size={15} /> Skills loaded this turn
            </h4>
            {r.skills.map((s) => (
              <div key={s.id}>
                <span>{s.label}</span>
                <span>
                  {s.tool
                    ? (r.autonomy ? "For “" : "After “") +
                      (tools[s.tool] || s.tool) +
                      "”"
                    : "Requested by the model"}
                </span>
              </div>
            ))}
          </div>
        )}
        {r?.events.map((e, i) => (
          <div key={i} className="source">
            <b>{tools[e.tool] || e.tool}</b>
            <p>
              {e.tool === "compare_recommendations" && comparisonStale
                ? "This comparison is historical or unconfirmed. Refresh it to view current findings."
                : e.result.answer || JSON.stringify(e.result)}
            </p>
            {e.result.sources && <Sources items={e.result.sources} />}
          </div>
        ))}
      </details>
      {a && (
        <button
          className="copy"
          title={
            comparisonStale
              ? "Run a current comparison before copying"
              : a.programme && stale
                ? "Refresh priorities before copying"
                : "Copy answer"
          }
          aria-label="Copy answer"
          disabled={comparisonStale || (!!a.programme && stale)}
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(
                a.comparison ? a.answer : r?.commentary || a.answer,
              );
              setCopied(true);
              setTimeout(() => setCopied(false), 1800);
            } catch {
              setCopied(false);
            }
          }}
        >
          {copied ? <Check /> : <Copy />}
        </button>
      )}
    </article>
  );
}
function Dialog({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const el = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = el.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      ref={el}
      aria-label={title}
      onCancel={close}
      onClick={(e) => {
        if (e.target === el.current) close();
      }}
    >
      <div className="inside">
        <div className="between">
          <h2>{title}</h2>
          <button aria-label="Close" onClick={close}>
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
function App() {
  const [showHypotheses, selectHypotheses] = useState(
    () =>
      new URLSearchParams(window.location.search).get("competitors") ===
      "hypotheses",
  );
  const [evalView, setEvalView] = useState(
    () =>
      new URLSearchParams(window.location.search).get("evaluation") ||
      "project",
  );
  const [decisionChoice, chooseDecision] = useState<{
    project: string;
    option: string;
  }>();
  const [scan, setScan] = useState(() => leadLocation());
  const [refreshState, setRefreshState] = useState<{
    project: string;
    status: "pending" | "failed";
  }>();
  const [platform, setPlatform] = useState("");
  const [records, setRecords] = useState(false);
  const [feed, setFeed] = useState("unknown");
  const focusRun = useRef("");
  const focusCheckpoint = useRef(false);
  const [data, setData] = useState<Workspace>(),
    [page, setPage] = useState<Page>("Chat"),
    [modal, setModal] = useState<Modal>("None"),
    [thread, setThread] = useState(""),
    [adaptive, setAdaptive] = useState<
      | boolean
      | "research"
      | "selection"
      | "guided"
      | "platform"
      | "objectives"
      | { parent: string; pages: number; shopper: string; snapshot?: string }
    >(false),
    [draft, setDraft] = useState(""),
    [procedurePick, setProcedurePick] = useState<ProcedurePick>(),
    [questionInFlight, setQuestionInFlight] = useState<{
      text: string;
      view: WorkspaceView;
      projectName: string;
    }>(),
    [calls, setCalls] = useState<ModelCall[]>([]),
    [steps, setSteps] = useState<string[]>([]),
    [preview, setPreview] = useState(""),
    [error, setError] = useState(""),
    [slot, setSlot] = useState(""),
    [evidenceQuestion, setEvidenceQuestion] = useState<EvidenceQuestion>(),
    [recordSlot, setRecordSlot] = useState(""),
    [buyer, setBuyer] = useState(""),
    [view, setView] = useState("lead"),
    [query, setQuery] = useState(""),
    [route, setRoute] = useState<Route>("offline"),
    [connection, setConnection] = useState<ModelConnection>(),
    [side, setSide] = useState(window.innerWidth > 760),
    [light, setLight] = useState(
      localStorage.getItem("appearance") === "light",
    ),
    [name, setName] = useState(
      localStorage.getItem("profile") || "Local admin",
    );
  const contextBuyer =
    (evidenceQuestion && data?.plan[evidenceQuestion.slot]?.case) || buyer;
  const input = useRef<HTMLTextAreaElement>(null),
    followDraft = useRef(true),
    scroll = useRef<HTMLDivElement>(null),
    latestNavigation = useRef(0),
    latestRefresh = useRef(0),
    navigationWaiters = useRef<(() => void)[] | null>(null),
    workspaceView = useRef<WorkspaceView>({ project: "", thread: "" }),
    failedQuestions = useRef(new Map<string, FailedQuestion>());
  const busy = !!questionInFlight,
    pending =
      questionInFlight?.view === workspaceView.current
        ? questionInFlight.text
        : "",
    project = data?.project,
    hasPlan = !!data?.coverage.planned,
    pid = project?.id || "";
  const history = thread ? data?.history.slice().reverse() || [] : [],
    current = data?.chats.find((t) => t.id === thread);
  useEffect(() => {
    const mobile = window.matchMedia("(max-width: 760px)");
    const adjust = () => setSide(!mobile.matches);
    mobile.addEventListener("change", adjust);
    return () => mobile.removeEventListener("change", adjust);
  }, []);
  useEffect(() => {
    if (!data) return;
    const params = new URLSearchParams();
    if (
      page === "Visibility scan" ||
      page === "Capture queue" ||
      page === "AI platforms" ||
      page === "Chat" ||
      page === "Project brief" ||
      page === "Evidence"
    ) {
      params.set(page === "Visibility scan" ? "lead" : "backTo", scan.step);
      if (scan.pair === 2) params.set("pair", "2");
      if (scan.scenario)
        params.set("scenario", scan.scenario === 1 ? "shared" : "decaf");
      if (scan.shopper) params.set("shopper", scan.shopper);
    }
    if (page === "Chat" && !thread) params.set("new", "1");
    if (page === "AI platforms") params.set("platforms", "1");
    if (page === "Project brief") params.set("brief", "1");
    if (
      (page === "Project brief" || (page === "Chat" && !thread)) &&
      evidenceQuestion
    ) {
      params.set("evidenceTask", evidenceQuestion.slot);
      params.set("evidenceRevision", evidenceQuestion.revision);
    }
    if (page === "Evidence") params.set("evidence", "1");
    if (page === "Chat" && !thread) {
      if (adaptive === "guided") params.set("guided", "1");
      if (!adaptive && buyer) params.set("buyer", buyer);
      if (adaptive === "platform") params.set("source", platform);
    }
    if (page === "Capture queue") {
      params.set("responses", recordSlot || records ? "records" : "1");
      if (recordSlot) params.set("response", recordSlot);
      params.set("task", slot);
      if (slot && Object.hasOwn(data.tasks, slot))
        params.set("source", data.tasks[slot].surface);
      else if (slot && Object.hasOwn(data.plan, slot))
        params.set("source", data.plan[slot].surface);
    }
    if (page === "Product matching") params.set("products", "1");
    if (page === "Candidates") params.set("candidates", "1");
    if (page === "Validation") params.set("validation", "1");
    if (page === "Campaign decision") params.set("decision", "1");
    if (page === "Intervention impact") params.set("impact", "1");
    if (page === "Retrieval simulation") params.set("simulation", "1");
    if (page === "Shopper intent") params.set("intent", "1");
    if (page === "Discoverability") params.set("experiment", "1");
    if (page === "Commerce protocols") params.set("protocols", "1");
    if (page === "Merchant readiness") params.set("merchant", "1");
    if (page === "Competitors")
      params.set("competitors", showHypotheses ? "hypotheses" : "1");
    if (page === "Digital coverage") params.set("discovery", "1");
    if (page === "Evaluation") params.set("evaluation", evalView);
    if (pid !== data.default_project) params.set("project", pid);
    if (thread) params.set("chat", thread);
    const key =
      pid + "/" + page + (page === "Visibility scan" ? "/" + scan.step : "");
    const previous = window.history.state?.key;
    const push =
      previous &&
      previous !== key &&
      (previous.includes("/Visibility scan/") ||
        page === "Visibility scan" ||
        page === "AI platforms" ||
        previous.endsWith("/AI platforms") ||
        page === "Capture queue" ||
        previous.endsWith("/Capture queue"));
    const url = params.size ? "?" + params.toString() : "/";
    const state = { key };
    if (push) window.history.pushState(state, "", url);
    else window.history.replaceState(state, "", url);
  }, [
    data,
    pid,
    thread,
    page,
    evalView,
    showHypotheses,
    scan,
    slot,
    records,
    buyer,
    platform,
    adaptive,
    recordSlot,
    evidenceQuestion,
  ]);
  useConnectionCleanup(connection);
  function close() {
    setModal("None");
    setQuery("");
  }
  function hide() {
    if (window.innerWidth <= 760) setSide(false);
  }
  const [setup, setSetup] = useState({
    initial: "",
    platform: "",
    example: false,
    advanced: false,
  });
  function startCampaign(initial = "", example = false, platform = "") {
    open("New project");
    setSetup({ initial, example, platform, advanced: false });
  }
  function open(m: Modal) {
    if (m === "New project")
      setSetup({ initial: "", platform: "", example: false, advanced: false });
    hide();
    setModal(m);
    setQuery("");
  }
  function go(p: Page) {
    hide();
    close();
    setPage(p);
    setRecordSlot("");
    setEvidenceQuestion(undefined);
    setError("");
    scroll.current?.scrollTo(0, 0);
  }
  function selectThread(id: string, project = workspaceView.current.project) {
    workspaceView.current = { project, thread: id };
    setThread(id);
    setProcedurePick(undefined);
  }
  function fresh(
    text = "",
    plan:
      | boolean
      | "guided"
      | "platform"
      | "research"
      | "selection"
      | "objectives" = false,
    evidence?: EvidenceQuestion,
  ) {
    if (busy) return;
    go("Chat");
    const failed = text
      ? undefined
      : failedQuestions.current.get(chatKey(pid, ""));
    const reference = failed?.request.evidence || evidence;
    setEvidenceQuestion(reference);
    setDraft(failed?.request.text || text);
    setAdaptive(
      failed
        ? (failed.request.mode === "programme" ||
            failed.request.mode === "resume") &&
          failed.request.agenda_id &&
          (failed.request.page_limit !== undefined ||
            !!failed.request.evidence_snapshot)
          ? {
              parent: failed.request.agenda_id,
              pages: failed.request.page_limit ?? 0,
              snapshot: failed.request.evidence_snapshot,
              shopper: failed.request.case,
            }
          : failed.request.mode === "guided" ||
              failed.request.mode === "platform" ||
              failed.request.mode === "research" ||
              failed.request.mode === "selection" ||
              failed.request.mode === "objectives"
            ? failed.request.mode
            : failed.request.mode === "autonomous"
        : plan,
    );
    if (failed) {
      setError(failed.error);
      setView(failed.request.view);
    }
    if (failed?.request.platform) setPlatform(failed.request.platform);
    if (failed?.request.scenario) setFeed(failed.request.scenario);
    else if (plan === "guided")
      setFeed(
        scan.step === "decision"
          ? ["unknown", "shared", "decaf"][scan.scenario]
          : "unknown",
      );
    selectThread("");
    setBuyer(
      failed?.request.case ||
        (reference && data?.plan[reference.slot]?.case) ||
        data?.campaign.default_case ||
        "",
    );
    setTimeout(() => input.current?.focus(), 30);
  }
  const workspaceError =
    "Couldn’t load the workspace. Check the local server and retry.";
  async function fetchWorkspace(p: string, t: string): Promise<Workspace> {
    const res = await workspaceFetch(
      "/api/workspace?" +
        (p ? "project=" + encodeURIComponent(p) : "") +
        (t ? "&thread=" + encodeURIComponent(t) : ""),
    );
    if (res.status === 401) window.location.replace("/login");
    if (!res.ok) throw Error();
    return res.json();
  }
  async function refreshWorkspace(p: string) {
    if (p !== workspaceView.current.project) return;
    const ticket = ++latestRefresh.current;
    setRefreshState({ project: p, status: "pending" });
    while (ticket === latestRefresh.current) {
      const waiters = navigationWaiters.current;
      if (waiters) {
        await new Promise<void>((resolve) => waiters.push(resolve));
        continue;
      }
      const view = workspaceView.current;
      if (p !== view.project) {
        setRefreshState(undefined);
        return;
      }
      const navigation = latestNavigation.current;
      const next = await fetchWorkspace(p, view.thread).catch(() => null);
      if (ticket !== latestRefresh.current) return;
      // The requested chat or project can change while the refresh is in flight.
      if (
        navigation !== latestNavigation.current ||
        view !== workspaceView.current
      )
        continue;
      if (next) {
        setData(next);
        setRefreshState(undefined);
        setError((current) => (current === workspaceError ? "" : current));
        return next;
      }
      setRefreshState({ project: p, status: "failed" });
      setError(workspaceError);
      return;
    }
  }
  async function refreshCurrentWorkspace() {
    await refreshWorkspace(pid);
  }
  async function navigate(
    p: string,
    t: string,
    init = false,
    landing: Page = "Chat",
  ) {
    const ticket = ++latestNavigation.current;
    navigationWaiters.current ??= [];
    try {
      const next = await fetchWorkspace(p, t);
      if (ticket !== latestNavigation.current) return;
      setData(next);
      setRefreshState((current) =>
        current?.project === next.project.id && current.status === "failed"
          ? undefined
          : current,
      );
      if (
        init &&
        !data &&
        next.personal &&
        localStorage.getItem("preferredRoute") !== "offline"
      )
        setRoute("personal");
      const params = new URLSearchParams(window.location.search);
      const savedResponse =
        init && params.has("responses") ? params.get("response") || "" : "";
      let destination: Page = savedResponse ? "Capture queue" : landing;
      if (
        next.project.active &&
        landing === "Chat" &&
        !t &&
        (!init || (!params.has("plan") && !params.has("new") && !savedResponse))
      )
        destination = "Visibility scan";
      if (next.project.id !== pid || init) {
        const loc = leadLocation(init ? params : undefined);
        if (
          next.project.id !== next.default_project ||
          next.project.template !== "grind"
        )
          loc.step = "project";
        if (!Object.hasOwn(next.campaign.profiles, loc.shopper))
          loc.shopper = "";
        setScan(loc);
      }
      if (init) {
        if (!next.pilot && params.has("evaluation")) destination = "Evaluation";
        else if (next.project.active && params.has("platforms"))
          destination = "AI platforms";
        else if (params.has("brief")) destination = "Project brief";
        else if (params.has("evidence")) destination = "Evidence";
        else if (next.project.active && params.has("lead"))
          destination = "Visibility scan";
        else if (next.project.active && next.decision && params.has("decision"))
          destination = "Campaign decision";
        else if (
          next.project.active &&
          next.interventions &&
          params.has("impact")
        )
          destination = "Intervention impact";
        else if (
          next.project.active &&
          next.candidates &&
          params.has("candidates")
        )
          destination = "Candidates";
        else if (
          next.project.active &&
          next.validation &&
          params.has("validation")
        )
          destination = "Validation";
        else if (
          next.project.active &&
          next.simulation &&
          params.has("simulation")
        )
          destination = "Retrieval simulation";
        else if (next.project.active && next.intent && params.has("intent"))
          destination = "Shopper intent";
        else if (
          next.project.active &&
          next.experiment &&
          params.has("experiment")
        )
          destination = "Discoverability";
        else if (
          next.project.active &&
          next.protocols &&
          params.has("protocols")
        )
          destination = "Commerce protocols";
        else if (next.project.active && next.merchant && params.has("merchant"))
          destination = "Merchant readiness";
        else if (
          next.project.active &&
          next.competition &&
          params.has("competitors")
        )
          destination = "Competitors";
        else if (
          (Object.keys(next.tasks).length ||
            Object.keys(next.plan).length ||
            savedResponse) &&
          params.has("responses")
        )
          destination = "Capture queue";
        else if (next.discovery.identity && params.has("products"))
          destination = "Product matching";
        else if (params.has("discovery")) destination = "Digital coverage";
      }
      go(destination);
      setRecordSlot(savedResponse);
      if (
        init &&
        new URLSearchParams(window.location.search).get("plan") === "grind"
      )
        startCampaign("", true);
      selectThread(t, next.project.id);
      const key = chatKey(next.project.id, t);
      const stored = failedQuestions.current.get(key);
      const saved =
        stored &&
        next.history.some((run) => run.id === stored.operation && run.result);
      if (saved) failedQuestions.current.delete(key);
      const pendingRun = t ? next.history[0] : undefined;
      const pendingTurn = pendingRun?.pending_turn;
      const recovered: FailedQuestion | undefined =
        pendingRun && pendingTurn
          ? {
              request: { ...pendingRun.question, ...pendingTurn },
              operation: pendingRun.id,
              error: "Check this interrupted turn before resending.",
              needsFreshRun: false,
            }
          : undefined;
      const failed = (saved ? undefined : stored) ?? recovered;
      if (failed === recovered && recovered) {
        failedQuestions.current.set(key, recovered);
        setRoute(recovered.request.route);
      }
      setProcedurePick(pickFor(failed?.request));
      const version = t
        ? next.history[0]?.result?.plugin ||
          next.chats.find((c) => c.id === t)?.version
        : "";
      const draftMode = init && !t && destination === "Chat";
      const evidenceTask = init ? params.get("evidenceTask") : null;
      const evidenceRevision = init ? params.get("evidenceRevision") : null;
      const linkedEvidence =
        evidenceTask &&
        evidenceRevision === next.revision &&
        supportsEvidence(next.plan[evidenceTask])
          ? { slot: evidenceTask, revision: evidenceRevision }
          : undefined;
      if (destination === "Project brief") setEvidenceQuestion(linkedEvidence);
      if (destination === "Chat")
        setEvidenceQuestion(
          failed?.request.evidence ||
            (t ? next.history[0]?.question.evidence : linkedEvidence),
        );
      const guided =
        !!version?.startsWith("guided-case-") ||
        !!(
          draftMode &&
          params.has("guided") &&
          next.project.id === next.default_project &&
          next.project.template === "grind"
        );
      const source = version?.startsWith("platform-v1/")
        ? version.split("/")[1]
        : draftMode
          ? params.get("source")
          : "";
      const scoped = source && next.platforms.includes(source) ? source : "";
      setPlatform(failed?.request.platform || scoped);
      const restoredLocation = init ? leadLocation(params) : scan;
      setFeed(
        failed?.request.scenario ||
          (version?.startsWith("guided-case-v2/")
            ? version.split("/")[1]
            : restoredLocation.step === "decision"
              ? ["unknown", "shared", "decaf"][restoredLocation.scenario]
              : "unknown"),
      );
      setDraft(
        failed?.request.text ||
          (draftMode
            ? linkedEvidence
              ? evidenceDiscussion
              : guided
                ? casePrompt(leadLocation(params))
                : scoped
                  ? platformQuestion(scoped)
                  : ""
            : ""),
      );
      setAdaptive(
        (failed?.request.mode === "programme" ||
          failed?.request.mode === "resume") &&
          failed.request.agenda_id &&
          (failed.request.page_limit !== undefined ||
            !!failed.request.evidence_snapshot)
          ? {
              parent: failed.request.agenda_id,
              pages: failed.request.page_limit ?? 0,
              snapshot: failed.request.evidence_snapshot,
              shopper: failed.request.case,
            }
          : failed?.request.mode === "guided" ||
              failed?.request.mode === "platform" ||
              failed?.request.mode === "research" ||
              failed?.request.mode === "selection" ||
              failed?.request.mode === "objectives"
            ? failed.request.mode
            : failed?.request.mode === "autonomous"
              ? true
              : guided
                ? "guided"
                : scoped
                  ? "platform"
                  : false,
      );
      if (failed) {
        setError(failed.error);
        setView(failed.request.view);
      }
      const last =
        failed?.request.case ||
        (t && next.history[0]?.question.case) ||
        (draftMode && !guided && !scoped ? params.get("buyer") : null);
      setBuyer(
        last && next.campaign.profiles[last]
          ? last
          : next.campaign.default_case,
      );
      const queue = init && destination === "Capture queue";
      const id = queue ? params.get("task") : null;
      const surface = queue ? params.get("source") : null;
      const available = Object.keys(next.tasks).length ? next.tasks : next.plan;
      const valid =
        id &&
        Object.hasOwn(available, id) &&
        (surface === null || available[id].surface === surface);
      const first =
        Object.keys(next.tasks).find(
          (k) =>
            !next.entries.some((e) => e.slot === k || e.slot === "field:" + k),
        ) ||
        Object.keys(next.tasks)[0] ||
        Object.keys(next.plan)[0] ||
        "";
      setSlot(id === null && surface === null ? first : valid && id ? id : "");
      setRecords(queue && params.get("responses") === "records");
    } catch {
      if (latestNavigation.current === ticket) setError(workspaceError);
    } finally {
      if (latestNavigation.current === ticket) {
        const waiters = navigationWaiters.current;
        navigationWaiters.current = null;
        waiters?.forEach((resume) => resume());
      }
    }
  }
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    void navigate(params.get("project") || "", params.get("chat") || "", true);
  }, []);
  useEffect(() => {
    const back = () => {
      if (busy) {
        window.history.forward();
        return;
      }
      const params = new URLSearchParams(window.location.search);
      void navigate(
        params.get("project") || "",
        params.get("chat") || "",
        true,
      );
    };
    window.addEventListener("popstate", back);
    return () => window.removeEventListener("popstate", back);
  }, [busy, pid, data]);
  useEffect(() => {
    document.documentElement.dataset.theme = light ? "light" : "dark";
    localStorage.setItem("appearance", light ? "light" : "dark");
  }, [light]);
  useEffect(() => {
    if (page === "Chat" && (thread || pending))
      requestAnimationFrame(() => {
        const area = scroll.current;
        if (!area) return;
        if (focusCheckpoint.current) {
          focusCheckpoint.current = false;
          const checkpoint = area.querySelector(
            '[aria-label="Research checkpoint"]',
          );
          if (checkpoint) {
            checkpoint.scrollIntoView({ block: "start" });
            return;
          }
        }
        const target =
          focusRun.current &&
          document.getElementById("turn-" + focusRun.current);
        if (target) {
          focusRun.current = "";
          const panel = target.querySelector<HTMLDetailsElement>(".turnChecks");
          if (panel) panel.open = true;
          (panel || target).scrollIntoView({ block: "center" });
          return;
        }
        const last = area.querySelector("article:last-child");
        if (pending && !followDraft.current) return;
        if (!last || pending) area.scrollTo(0, area.scrollHeight);
        else last.scrollIntoView({ block: "start" });
      });
  }, [page, thread, data, pending, steps, calls]);
  useEffect(() => {
    const area = scroll.current;
    if (pending && preview && area && followDraft.current)
      area.scrollTo({ top: area.scrollHeight, behavior: "instant" });
  }, [preview, pending]);
  useEffect(() => {
    const keys = (e: KeyboardEvent) => {
      if (modal !== "None") return;
      if (e.key === "Escape") hide();
      if ((e.metaKey || e.ctrlKey) && e.key === "k" && !busy) {
        e.preventDefault();
        open("Search chats");
      }
    };
    window.addEventListener("keydown", keys);
    return () => window.removeEventListener("keydown", keys);
  });
  async function changePlugin() {
    if (busy) return;
    const res = await post("/api/projects/" + pid + "/visibility", {
      active: !project?.active,
    }).catch(() => null);
    if (!res?.ok) return setError("Couldn’t change the plugin setting.");
    await refreshWorkspace(pid);
  }
  const procedureDigest =
    procedurePick &&
    draft === procedurePick.text &&
    buyer === procedurePick.case &&
    evidenceQuestion?.slot === procedurePick.evidence?.slot &&
    evidenceQuestion?.revision === procedurePick.evidence?.revision &&
    adaptive === (procedurePick.mode === "autonomous")
      ? procedurePick.procedure_digest
      : undefined;
  const picked = procedureDigest
    ? history
        .flatMap((run) => run.result?.procedure_choices ?? [])
        .find((choice) => choice.digest === procedureDigest)
    : undefined;
  async function ask() {
    const text = draft.trim();
    if (!text || busy || !project?.active) return;
    if (/sk-[a-zA-Z0-9_-]{20,}/.test(text)) {
      setDraft("");
      setError(
        data?.pilot && !data.hosted
          ? "Credentials are disabled in this demo."
          : "Use the model menu for keys. That message wasn’t sent.",
      );
      return;
    }
    if (
      !adaptive &&
      !evidenceQuestion &&
      !thread &&
      !data?.strategy &&
      !/^draft a procedure/i.test(text) &&
      /\b(?:improve|increase|measure|assess|explore|boost)\b.{0,45}\b(?:ai )?visibility\b/i.test(
        text,
      )
    ) {
      startCampaign(text);
      return;
    }
    if (
      (route === "openai" || route === "openrouter") &&
      route !== connection?.route
    ) {
      open("Model");
      return;
    }
    const selected = evidenceQuestion
      ? contextBuyer
      : adaptive === "guided" || adaptive === "platform"
        ? data!.campaign.default_case
        : typeof adaptive === "object"
          ? adaptive.shopper
          : shopperFor(text, buyer, data!.campaign);
    const request: TurnRequest = {
      text,
      case: selected,
      view,
      route,
      ...(evidenceQuestion ? { evidence: evidenceQuestion } : {}),
      ...(procedureDigest ? { procedure_digest: procedureDigest } : {}),
      ...(adaptive === "guided"
        ? { scenario: feed }
        : adaptive === "platform"
          ? { platform }
          : {}),
      ...(typeof adaptive === "object"
        ? adaptive.snapshot
          ? { agenda_id: adaptive.parent, evidence_snapshot: adaptive.snapshot }
          : { agenda_id: adaptive.parent, page_limit: adaptive.pages }
        : {}),
      mode:
        typeof adaptive === "object"
          ? adaptive.snapshot
            ? "resume"
            : "programme"
          : adaptive === "guided" ||
              adaptive === "platform" ||
              adaptive === "research" ||
              adaptive === "selection" ||
              adaptive === "objectives"
            ? adaptive
            : adaptive
              ? "autonomous"
              : "chat",
    };
    const key = chatKey(pid, thread);
    const retry = failedQuestions.current.get(key);
    const confirmPaid = route !== "offline" && retry?.confirmPaid === true;
    if (
      confirmPaid &&
      !window.confirm(
        "The previous turn may have used paid requests. Send a new turn that can use up to five more?",
      )
    )
      return;
    const unchanged =
      retry &&
      !retry.needsFreshRun &&
      retry.request.text === request.text &&
      retry.request.case === request.case &&
      retry.request.view === request.view &&
      retry.request.procedure_digest === request.procedure_digest &&
      retry.request.evidence?.slot === request.evidence?.slot &&
      retry.request.evidence?.revision === request.evidence?.revision &&
      retry.request.route === request.route &&
      retry.request.mode === request.mode &&
      retry.request.agenda_id === request.agenda_id &&
      retry.request.page_limit === request.page_limit &&
      retry.request.evidence_snapshot === request.evidence_snapshot &&
      retry.request.platform === request.platform &&
      retry.request.scenario === request.scenario;
    const operation = unchanged ? retry.operation : crypto.randomUUID();
    failedQuestions.current.delete(key);
    let origin = workspaceView.current;
    setBuyer(selected);
    setError("");
    followDraft.current = true;
    setQuestionInFlight({ text, view: origin, projectName: project.name });
    setCalls([]);
    setPreview("");
    setDraft("");
    setProcedurePick(undefined);
    setSteps([]);
    let t = thread;
    let failure = "";
    let needsFreshRun = false;
    let needsPaidConfirmation = false;
    try {
      const base = "/api/projects/" + pid + "/chats";
      if (!t) {
        const res = await post(base, {
          title: Array.from(text).slice(0, 68).join(""),
        });
        if (res.status === 401 && data?.pilot)
          window.location.replace("/login");
        if (!res.ok) throw Error("Couldn’t start a chat.");
        t = (await res.json()).id;
        if (origin === workspaceView.current) {
          selectThread(t);
          origin = workspaceView.current;
          setQuestionInFlight({
            text,
            view: origin,
            projectName: project.name,
          });
          setData((prev) =>
            prev?.project.id === pid
              ? {
                  ...prev,
                  history: [],
                  chats: [{ id: t, title: text.slice(0, 68) }, ...prev.chats],
                }
              : prev,
          );
        }
      }
      const headers: Record<string, string> = {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      };
      if (connection && connection.route === route) {
        if ("handle" in connection)
          headers["X-GTM-Connection"] = connection.handle;
        else headers.Authorization = "Bearer " + connection.key;
      }
      const res = await workspaceFetch(base + "/" + t + "/" + operation, {
        method: "POST",
        headers,
        body: JSON.stringify({
          ...request,
          ...(unchanged ? { retry: true } : {}),
          ...(confirmPaid ? { confirm_new_paid: true } : {}),
        }),
      });
      if (res.status === 401 && data?.pilot) window.location.replace("/login");
      if (res.status === 410 && route === "openrouter") {
        setConnection(undefined);
        setRoute("offline");
        throw Error(
          "OpenRouter expired or disconnected. Reconnect in Choose analyst model before resending.",
        );
      }
      if (!res.ok || !res.body)
        throw Error(
          res.status === 409
            ? typeof adaptive === "object"
              ? adaptive.snapshot
                ? "This checkpoint has changed. Check the latest saved research before resuming."
                : "Check the saved plan and page limit. Refresh research priorities if the evidence has changed."
              : "Chat unavailable. Check the plugin and any pending answer."
            : res.status === 401
              ? "Check the key in the model menu."
              : "Request failed. Check this conversation before trying again.",
        );
      const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
      let tail = "",
        completed = false;
      while (true) {
        const part = await reader.read();
        if (part.done) break;
        const lines = (tail + part.value).split("\n");
        tail = lines.pop() || "";
        for (const line of lines) {
          // Our POST endpoint emits one JSON data line per SSE frame. Older
          // deployments return newline-delimited JSON during a rolling upgrade.
          if (!line.trim() || line.startsWith(":")) continue;
          const event = JSON.parse(
            line.startsWith("data:") ? line.slice(5) : line,
          );
          if (event.error) {
            needsPaidConfirmation = event.code === "confirm_new_paid";
            needsFreshRun =
              needsPaidConfirmation || event.code === "retry_evidence_changed";
            throw Error(event.error);
          }
          if (event.result) completed = true;
          if (origin !== workspaceView.current) continue;
          if (
            event.reset_preview ||
            event.tool ||
            (event.result && event.result.status !== "complete")
          )
            setPreview("");
          else if (typeof event.delta === "string")
            setPreview((current) => (current + event.delta).slice(0, 5000));
          if (event.call) setCalls((prev) => [...prev, event.call]);
          if (event.plan)
            setSteps((prev) => [
              ...prev,
              (event.changed ? "Revised plan · " : "Plan · ") +
                event.plan.map((k: string) => tools[k] || k).join(" → "),
            ]);
          if (event.tool)
            setSteps((prev) => [...prev, tools[event.tool] || event.tool]);
          if (event.skill)
            setSteps((prev) => [
              ...prev,
              "Loaded skill · " + event.skill.label,
            ]);
        }
      }
      if (!completed)
        throw Error(
          "Connection interrupted. Check the saved result before resending.",
        );
    } catch (e) {
      failure = e instanceof Error ? e.message : "Request interrupted.";
    } finally {
      if (failure) setPreview("");
      const refreshed = t ? await refreshWorkspace(pid) : undefined;
      if (
        failure &&
        !refreshed?.history.some((run) => run.id === operation && run.result)
      ) {
        failedQuestions.current.set(chatKey(pid, t), {
          request,
          operation,
          error: failure,
          needsFreshRun,
          confirmPaid: needsPaidConfirmation,
        });
        const currentView = workspaceView.current;
        if (currentView.project === pid && currentView.thread === t) {
          setError(failure);
          setDraft((current) => current || text);
          setProcedurePick(pickFor(request));
        }
      }
      setPreview("");
      setQuestionInFlight(undefined);
      if (!failure && origin === workspaceView.current)
        setAdaptive(
          request.mode === "guided" || request.mode === "platform"
            ? request.mode
            : false,
        );
      setCalls([]);
      setSteps([]);
      setTimeout(() => {
        if (origin === workspaceView.current) input.current?.focus();
      }, 30);
    }
  }
  if (!data || !project)
    return (
      <div className="loading">
        {error ? (
          <>
            {error} <a href="/">Open home</a>
          </>
        ) : (
          "Opening DEPT®…"
        )}
      </div>
    );
  const models = { ...routeLabels, personal: data.model.name };
  const active = project.active;
  const guidedEvidence =
    (!data.pilot || data.hosted) && !data.campaign.replication;
  const guidedSlot =
    guidedEvidence &&
    supportsEvidence(data.plan[slot]) &&
    (!data.merchant || data.hosted);
  const hasResponseView =
    !!recordSlot ||
    (!guidedSlot && !!data.merchant && Object.keys(data.tasks).length > 0);
  const evidencePanel = (initial?: string, capturing = false) => (
    <CampaignEvidence
      key={pid + ":" + initial + ":" + capturing}
      data={data!}
      initial={initial}
      capturing={capturing}
      openCapture={showSlot}
      handle={
        connection && "handle" in connection ? connection.handle : undefined
      }
      connect={() => open("Model")}
      refresh={refreshCurrentWorkspace}
      discuss={(slot) => {
        fresh(evidenceDiscussion, false, { slot, revision: data.revision });
      }}
    />
  );
  const start = page === "Chat" && !history.length && !busy;
  const tools: Record<string, string> = {
    case_shortlists: "Recorded shortlists",
    case_destination: "Saved Grind links",
    case_decision: "Test plan",
    case_scope: "Case boundaries",
    platform_evidence: "Platform evidence",
    ...researchLabels,
    ...Object.fromEntries(data.tools.map((t) => [t.id, t.label])),
  };
  const { requests, starters: suggested } = suggestions(data.campaign);
  function platformQuestion(name: string) {
    return (
      "What evidence do we have from " +
      name +
      "? Separate reviewed answers from other samples."
    );
  }
  function askPlatform(name: string) {
    if (busy) return;
    setPlatform(name);
    fresh(platformQuestion(name), "platform");
  }
  function askCase() {
    fresh(casePrompt(scan), "guided");
  }
  const inCase =
    page === "Visibility scan" &&
    scan.step !== "project" &&
    data.project.id === data.default_project &&
    data.project.template === "grind";
  const source =
    page === "Capture queue" &&
    !records &&
    !recordSlot &&
    Object.hasOwn(data.tasks, slot) &&
    data.platforms.includes(data.tasks[slot].surface)
      ? data.tasks[slot].surface
      : "";
  function askHere() {
    if (inCase) return askCase();
    if (source) return askPlatform(source);
    if (
      page === "AI platforms" &&
      (data?.comparison?.platforms.length ?? 0) >= 2
    ) {
      if (refreshState?.project === pid) return;
      return fresh(
        data?.replication?.rounds
          ? requests.assess_replication
          : requests.compare_recommendations,
      );
    }
    fresh(requests.orchestrate_campaign);
    setBuyer(scan.shopper || data!.campaign.default_case);
  }
  function showSlot(id: string) {
    setRecords(false);
    setSlot(
      id || Object.keys(data!.tasks)[0] || Object.keys(data!.plan)[0] || "",
    );
    go("Capture queue");
  }
  function showRecord(slot: string) {
    go("Capture queue");
    setRecordSlot(slot);
  }
  const projectRows = data.projects.map((p) => (
    <button
      key={p.id}
      disabled={busy}
      className={"row " + (pid === p.id ? "selected" : "")}
      onClick={() => navigate(p.id, "")}
    >
      <Folder />
      <span>{p.name}</span>
      {pid === p.id && <span className="dot" />}
    </button>
  ));
  const chats = data.chats
    .filter((t) =>
      [t.title, t.route && routeLabels[t.route]].some((value) =>
        value?.toLowerCase().includes(query.toLowerCase()),
      ),
    )
    .map((t) => (
      <button
        key={t.id}
        disabled={busy}
        title={t.title}
        className={
          "row chatlink " +
          (t.id === thread && page === "Chat" ? "selected" : "")
        }
        onClick={() => navigate(pid, t.id)}
      >
        <span>
          {t.version?.startsWith("guided-case-")
            ? "Case · "
            : t.version?.startsWith("platform-v1/")
              ? t.version.split("/")[1] + " · "
              : "Project · "}
          {t.title}
        </span>
        {t.updated && (
          <small>
            {t.route && routeLabels[t.route] && <>{routeLabels[t.route]} · </>}
            <time dateTime={t.updated.replace(" ", "T") + "Z"}>
              {new Date(t.updated.replace(" ", "T") + "Z").toLocaleString(
                "en-GB",
                {
                  day: "numeric",
                  month: "short",
                  hour: "2-digit",
                  minute: "2-digit",
                },
              )}
            </time>
          </small>
        )}
      </button>
    ));
  const failed = failedQuestions.current.get(chatKey(pid, thread));
  const sendLabel = failed?.confirmPaid
    ? route === "offline"
      ? "Send message"
      : "Confirm new paid turn"
    : failed?.needsFreshRun
      ? "Run with current evidence"
      : "Send message";
  const composer = active ? (
    <div className="composer">
      {procedureDigest && (
        <div className="scopeLine">
          {picked
            ? picked.title + " · " + picked.task + " · v" + picked.revision
            : "Previously selected procedure"}
          <button type="button" onClick={() => setProcedurePick(undefined)}>
            Clear procedure
          </button>
        </div>
      )}
      {!adaptive && (
        <div className="scopeLine">
          {data.campaign.library && !evidenceQuestion && (
            <button
              type="button"
              disabled={busy}
              className="teachMethod"
              title="Start a reviewable procedure draft in this chat"
              onClick={() => {
                setDraft((text) =>
                  /^draft a procedure/i.test(text)
                    ? text
                    : "Draft a procedure: " + text,
                );
                input.current?.focus();
              }}
            >
              Draft procedure
            </button>
          )}
          Project evidence · {project.name} ·{" "}
          {data.campaign.profiles[contextBuyer]?.label}
          {evidenceQuestion && (
            <>
              {" · "}
              {data.plan[evidenceQuestion.slot]?.prompt ||
                "Previous question"}{" "}
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  setBuyer(contextBuyer);
                  setEvidenceQuestion(undefined);
                }}
              >
                Clear question
              </button>
            </>
          )}
        </div>
      )}
      {adaptive && (
        <div className="planMode">
          <span>
            {typeof adaptive === "object" ? (
              <>
                <b>
                  {adaptive.snapshot ? "Resume research" : "Combined research"}
                </b>{" "}
                · 4 checks total ·{" "}
                {adaptive.pages
                  ? "Sending allows up to " +
                    adaptive.pages +
                    " public page " +
                    (adaptive.pages === 1 ? "attempt" : "attempts") +
                    " across Grind, Ocado, Waitrose and Peeko"
                  : "Saved evidence only"}
              </>
            ) : adaptive === "platform" ? (
              <>
                <b>{platform}</b> · Project evidence only · All shoppers
              </>
            ) : adaptive === "guided" ? (
              <>
                <b>Guided case</b> · Recorded Grind evidence only
                {feed !== "unknown" &&
                  " · Hypothetical " +
                    (feed === "shared" ? "shared" : "Decaf") +
                    " URL"}
              </>
            ) : adaptive === "objectives" ? (
              <>
                <b>Research objectives</b> · Up to 4 checks of saved evidence.
                No public page reads
              </>
            ) : adaptive === "selection" ? (
              <>
                <b>Retail source selection</b> · Sending allows up to 4 public
                page reads across Waitrose, Peeko, Ocado and All Decaf
              </>
            ) : adaptive === "research" ? (
              <>
                <b>Live product research</b> · Sending this question allows up
                to 4 public page reads on grind.co.uk
              </>
            ) : (
              <>
                <b>Autonomous campaign</b> · Up to 4 read-only checks
              </>
            )}
            {route === "offline"
              ? adaptive === "guided" || adaptive === "platform"
                ? " · Offline"
                : typeof adaptive !== "boolean"
                  ? " · Local planner"
                  : " · Offline policy"
              : " · Up to 5 model requests"}
          </span>
          <button
            disabled={busy}
            onClick={() =>
              adaptive === "guided" || adaptive === "platform"
                ? fresh()
                : setAdaptive(false)
            }
          >
            {adaptive === "guided" || adaptive === "platform"
              ? "New project chat"
              : "Use chat"}
          </button>
        </div>
      )}
      <textarea
        autoFocus={window.innerWidth > 760}
        ref={input}
        value={draft}
        maxLength={800}
        rows={2}
        aria-label="Message"
        placeholder={
          adaptive === "guided"
            ? "Ask about the shortlist, the link or the test…"
            : start
              ? "Ask about " + data.knowledge.brief.brand + "’s visibility…"
              : "Ask a follow-up…"
        }
        onChange={(e) => {
          setProcedurePick(undefined);
          setDraft(e.target.value);
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            void ask();
          }
        }}
      />
      <div className="bar">
        <button
          aria-label="Conversation settings"
          title="Conversation settings"
          disabled={busy}
          onClick={() => open("Context")}
        >
          <SlidersHorizontal />
        </button>
        <button className="plug" onClick={() => go("Plugins")}>
          <ScanEye /> AI Visibility
        </button>
        <div className="spacer" />
        <button
          aria-label="Choose analyst model"
          title={route === "offline" ? "No API spend" : "Uses API credits"}
          className="model"
          disabled={busy || (data.pilot && !data.hosted)}
          onClick={() => open("Model")}
        >
          {models[route]}
          <ChevronDown />
        </button>
        <button
          className="send"
          aria-label={sendLabel}
          title={sendLabel}
          disabled={!draft.trim() || busy}
          onClick={ask}
        >
          <ArrowUp />
        </button>
      </div>
    </div>
  ) : (
    <div className="paused">
      <p>AI Visibility is off for this project.</p>
      <button className="primary" onClick={() => go("Plugins")}>
        Manage plugins <ArrowUpRight />
      </button>
    </div>
  );
  const initials = name
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0])
    .join("")
    .toUpperCase();
  return (
    <main className={side ? "expanded" : ""}>
      {side && (
        <button
          aria-label="Close navigation"
          className="veil"
          onClick={() => setSide(false)}
        />
      )}
      <aside>
        <div className="brand">
          <span className="wordmark" aria-label="DEPT®" role="img" />
          <button aria-label="Collapse sidebar" onClick={() => setSide(false)}>
            <PanelLeft />
          </button>
        </div>
        <nav className="ldNav">
          {active && (
            <button
              className={
                "row " + (page === "Visibility scan" ? "selected" : "")
              }
              onClick={() => go("Visibility scan")}
            >
              <ScanEye />
              Visibility scan
            </button>
          )}
          <button disabled={busy} className="row new" onClick={() => fresh()}>
            <SquarePen />
            New chat
          </button>
          <button
            disabled={busy}
            className="row"
            onClick={() => open("Search chats")}
          >
            <Search />
            Search chats<kbd>⌘ K</kbd>
          </button>
          {active && (
            <button
              className={"row " + (page === "AI platforms" ? "selected" : "")}
              onClick={() => go("AI platforms")}
            >
              <Network />
              Shopper platforms &amp; sources
            </button>
          )}
          <details
            className="ldTools"
            open={page !== "Visibility scan" && page !== "AI platforms"}
          >
            <summary className="row">
              <SlidersHorizontal />
              Analysis tools
              <ChevronDown />
            </summary>
            <button
              className={"row " + (page === "Plugins" ? "selected" : "")}
              onClick={() => go("Plugins")}
            >
              <Blocks />
              Plugins
            </button>
            {active && (
              <button
                className={
                  "row " +
                  (["Product matching", "Digital coverage"].includes(page)
                    ? "selected"
                    : "")
                }
                onClick={() => go("Digital coverage")}
              >
                <ScanSearch />
                Digital coverage
              </button>
            )}
            {active && !!Object.keys(data.tasks).length && (
              <button
                className={
                  "row " + (page === "Capture queue" ? "selected" : "")
                }
                onClick={() =>
                  showSlot(
                    Object.keys(data.tasks).find(
                      (k) =>
                        !data.entries.some(
                          (r) => r.slot === k || r.slot === "field:" + k,
                        ),
                    ) || "",
                  )
                }
              >
                <ClipboardList /> AI responses
              </button>
            )}
            {active && data.competition && (
              <button
                className={"row " + (page === "Competitors" ? "selected" : "")}
                onClick={() => {
                  go("Competitors");
                  void refreshWorkspace(pid);
                }}
              >
                <Scale />
                Competitors
              </button>
            )}
            {active && data.merchant && (
              <button
                className={
                  "row " + (page === "Merchant readiness" ? "selected" : "")
                }
                onClick={() => {
                  go("Merchant readiness");
                  void refreshWorkspace(pid);
                }}
              >
                <Store /> Merchant readiness
              </button>
            )}
            {active && data.protocols && (
              <button
                className={
                  "row " + (page === "Commerce protocols" ? "selected" : "")
                }
                onClick={() => {
                  go("Commerce protocols");
                  void refreshWorkspace(pid);
                }}
              >
                <Network /> Commerce protocols
              </button>
            )}
            {active && data.experiment && (
              <button
                className={
                  "row " + (page === "Discoverability" ? "selected" : "")
                }
                onClick={() => {
                  go("Discoverability");
                  void refreshWorkspace(pid);
                }}
              >
                <ListOrdered /> Discoverability
              </button>
            )}
            {active && data.intent && (
              <button
                className={
                  "row " + (page === "Shopper intent" ? "selected" : "")
                }
                onClick={() => {
                  go("Shopper intent");
                  void refreshWorkspace(pid);
                }}
              >
                <TextSearch /> Shopper intent
              </button>
            )}
            {active && data.decision && (
              <button
                className={
                  "row " + (page === "Campaign decision" ? "selected" : "")
                }
                onClick={() => {
                  chooseDecision(undefined);
                  go("Campaign decision");
                  void refreshWorkspace(pid);
                }}
              >
                <ClipboardList /> Campaign decision
              </button>
            )}
            {active && data.interventions && (
              <button
                className={
                  "row " + (page === "Intervention impact" ? "selected" : "")
                }
                onClick={() => {
                  go("Intervention impact");
                  void refreshWorkspace(pid);
                }}
              >
                <ChartNoAxesCombined /> Intervention impact
              </button>
            )}
            {active && data.simulation && (
              <button
                className={
                  "row " + (page === "Retrieval simulation" ? "selected" : "")
                }
                onClick={() => {
                  go("Retrieval simulation");
                  void refreshWorkspace(pid);
                }}
              >
                <GitCompare /> Retrieval simulation
              </button>
            )}
            {active && data.validation && (
              <button
                className={"row " + (page === "Validation" ? "selected" : "")}
                onClick={() => {
                  go("Validation");
                  void refreshWorkspace(pid);
                }}
              >
                <ListChecks /> Validation
              </button>
            )}
            {active && data.candidates && (
              <button
                className={"row " + (page === "Candidates" ? "selected" : "")}
                onClick={() => {
                  go("Candidates");
                  void refreshWorkspace(pid);
                }}
              >
                <ListFilter /> Candidates
              </button>
            )}
            {hasPlan && (
              <button
                className={
                  "row " +
                  (page === "Evidence" ||
                  (page === "Capture queue" && !Object.keys(data.tasks).length)
                    ? "selected"
                    : "")
                }
                onClick={() => go("Evidence")}
              >
                <ClipboardList />
                Evidence
                <span className="number">
                  {data.coverage.reviewed}/{data.coverage.planned}
                </span>
              </button>
            )}
            {!data.pilot && (
              <button
                className={"row " + (page === "Evaluation" ? "selected" : "")}
                onClick={() => {
                  setEvalView("project");
                  go("Evaluation");
                }}
              >
                <FlaskConical />
                Agent evaluation
              </button>
            )}
          </details>
        </nav>
        <div className="lists">
          <div className="label">
            Projects
            <button
              aria-label="New project"
              title="New project"
              disabled={busy}
              onClick={() => open("New project")}
            >
              <FolderPlus />
            </button>
          </div>
          {projectRows}
          <div className="label">Resume a chat</div>
          {chats.length ? (
            chats
          ) : (
            <p className="hint">Your first chat will appear here.</p>
          )}
        </div>
        {data.hosted && (
          <button className="row" disabled={busy} onClick={() => open("Model")}>
            <KeyRound />
            {route === "offline" ? "Analyst model" : models[route]}
            <ChevronRight />
          </button>
        )}
        {data.pilot ? (
          <form action="/logout" method="post">
            {pageToken && <input type="hidden" name="page" value={pageToken} />}
            <button className="row" disabled={busy}>
              {data.hosted ? "Sign out of workspace" : "Sign out and reset"}
            </button>
          </form>
        ) : (
          <button
            className="profile"
            aria-label="Profile and settings"
            onClick={() => open("Settings")}
          >
            <span className="avatar">{initials}</span>
            <span>
              {name}
              <small>Local workspace</small>
            </span>
            <ChevronsUpDown />
          </button>
        )}
      </aside>
      <div className="work">
        <header>
          {!side && (
            <button aria-label="Open sidebar" onClick={() => setSide(true)}>
              <PanelLeft />
            </button>
          )}
          <button
            className="breadcrumb"
            disabled={busy}
            onClick={() => open("Projects")}
          >
            <Folder />
            <span>{project.name}</span>
            <ChevronDown />
          </button>
          <span className="crumb">
            {page === "Chat"
              ? current?.title || "New chat"
              : page === "Capture queue" && Object.keys(data.tasks).length
                ? "AI responses"
                : page}
          </span>
          <div className="spacer" />
          {active && page !== "Visibility scan" && (
            <button
              aria-label="Return to visibility scan"
              title="Visibility scan"
              onClick={() => go("Visibility scan")}
            >
              <ScanEye />
              <span className="wide">Scan</span>
            </button>
          )}
          {page !== "Chat" && (
            <button
              className="askLabel"
              disabled={
                busy ||
                (page === "AI platforms" &&
                  refreshState?.project === pid &&
                  (data.comparison?.platforms.length ?? 0) >= 2)
              }
              onClick={active ? askHere : () => go("Chat")}
              aria-label={
                !active
                  ? "Chat"
                  : inCase
                    ? "Ask about the guided case"
                    : source
                      ? "Ask about " + source
                      : "Ask about my project"
              }
            >
              <span className="wide">
                {!active
                  ? "Chat"
                  : inCase
                    ? "Ask about the case"
                    : source
                      ? "Ask about " + source
                      : "Ask about my project"}
              </span>
              <span className="askShort">
                {!active
                  ? "Chat"
                  : inCase
                    ? "Ask case"
                    : source
                      ? "Ask source"
                      : "Ask project"}
              </span>
            </button>
          )}
          <button
            title="Project brief"
            aria-label="Project brief"
            onClick={() => go("Project brief")}
          >
            <FileText />
            <span className="wide">Brief</span>
          </button>
          {data.pilot && (
            <form action="/logout" method="post">
              {pageToken && (
                <input type="hidden" name="page" value={pageToken} />
              )}
              <button disabled={busy} aria-label="Sign out">
                Sign out
              </button>
            </form>
          )}
          <button
            title="Toggle theme"
            aria-label="Toggle theme"
            onClick={() => setLight(!light)}
          >
            {light ? <Moon /> : <Sun />}
          </button>
        </header>
        <div
          ref={scroll}
          className={"scroll " + (start ? "start" : "")}
          onScroll={({ currentTarget: area }) => {
            if (pending && preview)
              followDraft.current =
                area.scrollHeight - area.scrollTop - area.clientHeight < 64;
          }}
        >
          {start ? (
            <div className="welcome measure">
              <Mark play />
              <h1>
                {adaptive === "guided"
                  ? "Ask about the Grind case"
                  : adaptive === "platform"
                    ? platform
                    : "What should we explore?"}
              </h1>
              {composer}
              {adaptive === "guided" && (
                <div className="casePrompts">
                  {[
                    "What can I claim?",
                    "What did the shopper see?",
                    "Who acts next?",
                  ].map((q) => (
                    <button
                      key={q}
                      onClick={() => {
                        setDraft(q);
                        input.current?.focus();
                      }}
                    >
                      {q}
                    </button>
                  ))}
                </div>
              )}
              {active && !adaptive && (
                <div className="starters">
                  {data.recent_research && (
                    <button
                      onClick={() => {
                        focusCheckpoint.current = true;
                        void navigate(pid, data.recent_research!);
                      }}
                    >
                      <ScanSearch />
                      <span>Return to saved research</span>
                      <ArrowUpRight />
                    </button>
                  )}
                  <button
                    onClick={() =>
                      fresh(data.objectives.question, "objectives")
                    }
                  >
                    <ClipboardList />
                    <span>Prioritise research questions</span>
                    <ArrowUpRight />
                  </button>
                  {!data.pilot && (
                    <button onClick={() => fresh(requests.autonomous, true)}>
                      <ScanSearch />
                      <span>Plan and run campaign checks</span>
                      <ArrowUpRight />
                    </button>
                  )}
                  {(pid === data.default_project ||
                    data.campaign.replication?.factor === "occasion") && (
                    <button
                      onClick={() => fresh(requests.analyse_shopper_occasions)}
                    >
                      <FlaskConical />
                      <span>Compare shopper occasions and blends</span>
                      <ArrowUpRight />
                    </button>
                  )}
                  {pid === data.default_project && !data.strategy && (
                    <button onClick={() => startCampaign("", true)}>
                      <ClipboardList />
                      <span>Plan a UK campaign for Grind decaf pods</span>
                      <ArrowUpRight />
                    </button>
                  )}
                  {suggested
                    .filter(
                      (s) =>
                        pid !== data.default_project ||
                        data.strategy ||
                        s.ask !== requests.test_copy,
                    )
                    .map(({ icon: Icon, text, ask }) => (
                      <button
                        key={text}
                        onClick={() => {
                          setDraft(ask);
                          input.current?.focus();
                        }}
                      >
                        <Icon />
                        <span>{text}</span>
                        <ArrowUpRight />
                      </button>
                    ))}
                </div>
              )}
            </div>
          ) : page === "Chat" ? (
            <div className="measure feed">
              {history.map((r) => (
                <Answer
                  chooseProcedure={
                    active && !busy && (!draft || !!procedureDigest)
                      ? (choice) => {
                          setAdaptive(
                            r.result?.autonomy?.mode === "autonomous",
                          );
                          setBuyer(r.question.case);
                          setView(r.question.view);
                          setEvidenceQuestion(r.question.evidence);
                          setDraft(r.question.text);
                          setProcedurePick({
                            ...r.question,
                            procedure_digest: choice.digest,
                            mode:
                              r.result?.autonomy?.mode === "autonomous"
                                ? "autonomous"
                                : "chat",
                          });
                          input.current?.focus();
                        }
                      : undefined
                  }
                  teach={
                    active && data.campaign.library && !busy
                      ? () => {
                          setAdaptive(false);
                          setEvidenceQuestion(undefined);
                          setDraft((text) =>
                            /^draft a procedure/i.test(text)
                              ? text
                              : "Draft a procedure: " + text,
                          );
                          input.current?.focus();
                        }
                      : undefined
                  }
                  openEvidence={
                    active &&
                    guidedEvidence &&
                    (!r.question.evidence ||
                      (r.question.evidence.revision === data.revision &&
                        supportsEvidence(data.plan[r.question.evidence.slot])))
                      ? () => {
                          go("Project brief");
                          setEvidenceQuestion(r.question.evidence);
                        }
                      : undefined
                  }
                  experiments={
                    active && data.replication?.frozen && !busy
                      ? {
                          project: pid,
                          saved: data.contentReview,
                          ask: () => fresh(requests.test_product_content),
                          refresh: refreshCurrentWorkspace,
                          created: (id) =>
                            navigate(id, "", false, "AI platforms"),
                        }
                      : undefined
                  }
                  citations={
                    active && data.replication?.frozen && !busy
                      ? () => fresh(requests.optimise_variant_citations)
                      : undefined
                  }
                  impact={
                    active && data.replication?.frozen && !busy
                      ? () => fresh(requests.estimate_commercial_impact)
                      : undefined
                  }
                  repair={
                    active && !busy
                      ? () => fresh(requests.validate_blend_repair)
                      : undefined
                  }
                  tools={tools}
                  currentComparison={data.comparison}
                  comparisonRefresh={
                    refreshState?.project === pid
                      ? refreshState.status
                      : undefined
                  }
                  retryComparisonWorkspace={
                    active &&
                    refreshState?.project === pid &&
                    refreshState.status === "failed"
                      ? () => void refreshWorkspace(pid)
                      : undefined
                  }
                  refreshComparison={
                    active && !busy
                      ? () => fresh(requests.compare_recommendations)
                      : undefined
                  }
                  model={data.model}
                  key={r.id}
                  save={async (verdict, lesson) => {
                    const navigation = latestNavigation.current;
                    const response = await post(
                      "/api/projects/" +
                        pid +
                        "/chats/" +
                        thread +
                        "/reviews/" +
                        r.id,
                      { verdict, lesson, expected_seq: r.feedback?.seq || 0 },
                    );
                    if (!response.ok) throw Error();
                    if (
                      navigation === latestNavigation.current &&
                      thread === workspaceView.current.thread
                    )
                      focusRun.current = r.id;
                    await refreshWorkspace(pid);
                  }}
                  run={r}
                  checkpoint={
                    data.continuation?.id === r.id ? data.continuation : null
                  }
                  recover={
                    active &&
                    !busy &&
                    data.continuation?.id === r.id &&
                    data.continuation.recovery
                      ? () => {
                          const saved = data.continuation!.recovery!;
                          const request: TurnRequest = {
                            ...saved.question,
                            route: saved.route,
                            mode: "resume",
                            agenda_id: saved.parent,
                            evidence_snapshot: saved.snapshot,
                          };
                          failedQuestions.current.set(chatKey(pid, thread), {
                            request,
                            operation: saved.operation,
                            error: "",
                            needsFreshRun: false,
                          });
                          setAdaptive({
                            parent: saved.parent,
                            pages: 0,
                            snapshot: saved.snapshot,
                            shopper: saved.question.case,
                          });
                          setDraft(saved.question.text);
                          setBuyer(saved.question.case);
                          setView(saved.question.view);
                          setRoute(saved.route);
                          setError("");
                          setTimeout(() => input.current?.focus(), 30);
                        }
                      : undefined
                  }
                  discard={
                    active &&
                    !busy &&
                    data.continuation?.id === r.id &&
                    data.continuation.discardable
                      ? async () => {
                          const response = await post(
                            `/api/projects/${pid}/chats/${thread}/resume/${r.id}/abandon`,
                            {},
                          );
                          if (!response.ok) throw Error();
                          const key = chatKey(pid, thread);
                          const restored = failedQuestions.current.get(key);
                          if (restored?.operation === r.id) {
                            failedQuestions.current.delete(key);
                            if (
                              workspaceView.current.project === pid &&
                              workspaceView.current.thread === thread
                            ) {
                              setDraft((current) =>
                                current === restored.request.text
                                  ? ""
                                  : current,
                              );
                              setAdaptive(false);
                              setError("");
                            }
                          }
                          await refreshWorkspace(pid);
                        }
                      : undefined
                  }
                  prepare={
                    active && !busy
                      ? (pages, snapshot) => {
                          setAdaptive({
                            parent: r.id,
                            pages,
                            snapshot,
                            shopper: r.question.case,
                          });
                          setBuyer(r.question.case);
                          setDraft(
                            snapshot && data.continuation?.question
                              ? data.continuation.question
                              : data.objectives.programme,
                          );
                          setTimeout(() => input.current?.focus(), 30);
                        }
                      : undefined
                  }
                  stale={
                    r.result?.autonomy?.snapshot !== data.objectives.snapshot ||
                    r.result?.report?.catalogue !== data.discovery.revision ||
                    agendaUnavailable(r, data.history)
                  }
                  follow={
                    active
                      ? (action, slotId) => {
                          switch (action) {
                            case "brief":
                              return go("Project brief");
                            case "coverage":
                              return go("Digital coverage");
                            case "merchant":
                              return go("Merchant readiness");
                            case "matching":
                              return go("Product matching");
                            case "capture":
                              if (slotId) showSlot(slotId);
                              return;
                            case "selection":
                              if (data.discovery.selection)
                                fresh(data.discovery.selection, "selection");
                              return;
                            case "research":
                              if (data.research)
                                fresh(data.research, "research");
                              return;
                            case "campaign":
                              fresh(requests.autonomous, true);
                              break;
                            case "refresh":
                              fresh(data.objectives.question, "objectives");
                              break;
                          }
                          if (data.campaign.profiles[r.question.case])
                            setBuyer(r.question.case);
                        }
                      : undefined
                  }
                  matchProducts={
                    active && data.discovery.identity
                      ? () => go("Product matching")
                      : undefined
                  }
                  decision={
                    data.decision ? () => go("Campaign decision") : undefined
                  }
                  show={showSlot}
                  showRecord={showRecord}
                  campaign={data.campaign}
                />
              ))}
              {pending && (
                <article>
                  <div className="bubble">{pending}</div>
                  <Investigation calls={calls} running />
                  {steps.map((s, i) => (
                    <div className="step" key={i}>
                      <Check />
                      {s}
                    </div>
                  ))}
                  <div className="working" role="status">
                    <Mark />
                    {preview
                      ? "Draft answer · checking before saving…"
                      : steps.length
                        ? "Checking the evidence…"
                        : "Working on your question…"}
                  </div>
                  {preview && (
                    <p className="answerPreview" aria-busy="true">
                      {preview}
                    </p>
                  )}
                </article>
              )}
            </div>
          ) : (
            <div
              className={
                page === "Visibility scan" || page === "AI platforms"
                  ? "ldPage"
                  : "measure sheet"
              }
            >
              {page === "AI platforms" && active && (
                <Platforms
                  data={data}
                  busy={busy}
                  comparisonRefresh={
                    refreshState?.project === pid
                      ? refreshState.status
                      : undefined
                  }
                  retryWorkspace={
                    refreshState?.project === pid &&
                    refreshState.status === "failed"
                      ? () => void refreshWorkspace(pid)
                      : undefined
                  }
                  collect={(id) => {
                    if (Object.hasOwn(data.plan, id))
                      setScan({
                        ...scan,
                        step: "project",
                        shopper: data.plan[id].case,
                      });
                    showSlot(id);
                  }}
                  shopper={scan.shopper || data.campaign.default_case}
                  analyse={askPlatform}
                  compare={() => fresh(requests.compare_recommendations)}
                  assess={() => fresh(requests.assess_replication)}
                  choose={() => fresh(requests.select_experiment)}
                  diagnose={() => fresh(requests.diagnose_storefront)}
                  repair={() => fresh(requests.validate_blend_repair)}
                  impact={() => fresh(requests.estimate_commercial_impact)}
                  citations={() => fresh(requests.optimise_variant_citations)}
                  content={() => fresh(requests.test_product_content)}
                  occasions={() => fresh(requests.analyse_shopper_occasions)}
                  reconcile={() => fresh(requests.reconcile_recommendations)}
                  refresh={refreshCurrentWorkspace}
                  created={(id) => navigate(id, "", false, "AI platforms")}
                  plan={(name) => {
                    const original = data.campaign.documents.find(
                      (d) => d.title === "Original campaign request",
                    )?.text;
                    startCampaign(
                      original || "",
                      !original && !!data.merchant,
                      name,
                    );
                  }}
                />
              )}
              {page === "Visibility scan" &&
              active &&
              refreshState?.project === pid ? (
                refreshState.status === "pending" ? (
                  <div role="status" className="lead">
                    Refreshing the project evidence…
                  </div>
                ) : (
                  <div className="lead">
                    <p role="alert">
                      Couldn’t refresh the project evidence. The review is
                      unavailable until it is refreshed.
                    </p>
                    <button onClick={() => void refreshWorkspace(pid)}>
                      Retry workspace refresh
                    </button>
                  </div>
                )
              ) : (
                page === "Visibility scan" &&
                active && (
                  <Lead
                    key={pid}
                    data={data}
                    location={scan}
                    busy={busy}
                    change={(next) => {
                      if (next.step !== scan.step)
                        scroll.current?.scrollTo({
                          top: 0,
                          behavior: "instant",
                        });
                      setScan(next);
                    }}
                    askCase={askCase}
                    occasions={() => fresh(requests.analyse_shopper_occasions)}
                    capture={showSlot}
                    showRecord={showRecord}
                    resume={(chat) => {
                      focusCheckpoint.current = true;
                      void navigate(pid, chat);
                    }}
                    open={(target) => {
                      if (target === "Campaign decision")
                        chooseDecision(undefined);
                      go(target);
                    }}
                    discuss={(action, shopper) => {
                      if (busy) return;
                      if (action === "priorities")
                        fresh(data.objectives.question, "objectives");
                      else fresh(requests.orchestrate_campaign);
                      setBuyer(shopper);
                    }}
                  />
                )
              )}
              {EvaluationHub && !data.pilot && page === "Evaluation" && (
                <Suspense fallback={<p role="status">Loading evaluations…</p>}>
                  <EvaluationHub
                    data={data}
                    tools={tools}
                    view={evalView}
                    choose={(tab) => {
                      setEvalView(tab);
                      scroll.current?.scrollTo(0, 0);
                    }}
                    open={(chat, id) => {
                      focusRun.current = id;
                      void navigate(pid, chat);
                    }}
                  />
                </Suspense>
              )}
              {page === "Plugins" && (
                <>
                  <h1>Plugins</h1>
                  <p className="sub">
                    Manage the tools available to chats in {project.name}.
                  </p>
                  <div className="pluginRow">
                    <div className="tile">
                      <ScanEye />
                    </div>
                    <div>
                      <h2>{data.plugin.name}</h2>
                      <p>{data.plugin.description}</p>
                    </div>
                    <button
                      role="switch"
                      aria-label={data.plugin.name}
                      aria-checked={active}
                      disabled={busy}
                      onClick={changePlugin}
                    >
                      <span />
                    </button>
                  </div>
                  <details>
                    <summary>
                      Analyst skills · {data.plugin.skills.length}
                    </summary>
                    <p className="sub">
                      The agent starts with this directory. Each tool loads its
                      matching guidance for the current turn. A live model can
                      request extra skills as it works.
                    </p>
                    <ul className="skillList">
                      {data.plugin.skills.map((s) => (
                        <li key={s.id}>
                          <b>{s.label}</b>
                          <span>{s.description}</span>
                          <small>
                            {data.tools
                              .filter((t) => t.skill === s.id)
                              .map((t) => t.label)
                              .join(" · ") || "On request by the live model"}
                          </small>
                        </li>
                      ))}
                    </ul>
                  </details>
                  <div className="between">
                    <h3>Visibility tools · {data.tools.length}</h3>
                    <span className="sub">{active ? "Active" : "Off"}</span>
                  </div>
                  {data.tools.map((t) => (
                    <button
                      className="tool"
                      key={t.id}
                      disabled={!active || busy}
                      onClick={() => fresh(requests[t.id])}
                    >
                      <span>
                        {t.label}
                        <small>{t.description}</small>
                      </span>
                      <ArrowUpRight />
                    </button>
                  ))}
                </>
              )}
              {(page === "Digital coverage" || page === "Product matching") &&
                (active ? (
                  <Discovery
                    pilot={data.pilot}
                    key={pid}
                    open={showRecord}
                    matching={page === "Product matching"}
                    showMatching={(on) =>
                      go(on ? "Product matching" : "Digital coverage")
                    }
                    id={pid}
                    subject={[
                      data.campaign.brief.brand,
                      data.campaign.brief.item,
                      data.campaign.brief.market,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                    selectSources={
                      data.discovery.selection
                        ? () => fresh(data.discovery.selection!, "selection")
                        : undefined
                    }
                    board={data.discovery}
                    changed={(next) =>
                      setData((prev) =>
                        prev?.project.id === pid
                          ? { ...prev, discovery: next }
                          : prev,
                      )
                    }
                    ask={() => fresh(requests.verify_coverage)}
                  />
                ) : (
                  <p>Activate AI Visibility to explore sources.</p>
                ))}
              {page === "Candidates" && active && data.candidates && (
                <Candidates
                  key={pid}
                  data={data.candidates}
                  entries={data.entries}
                  show={showSlot}
                  showRecord={showRecord}
                  search={() => go("Digital coverage")}
                  ask={(compare) =>
                    fresh(
                      compare
                        ? requests.compare_candidate_coverage
                        : requests.discover_candidates,
                    )
                  }
                />
              )}
              {page === "Validation" && active && data.validation && (
                <Validation
                  key={pid}
                  data={data.validation}
                  entries={data.entries}
                  show={showSlot}
                  showRecord={showRecord}
                  ask={() => fresh(requests.validate_simulation)}
                />
              )}
              {page === "Campaign decision" && active && data.decision && (
                <Decision
                  key={pid + data.decision.revision}
                  data={data.decision}
                  initial={
                    decisionChoice?.project === pid
                      ? decisionChoice.option
                      : undefined
                  }
                  refresh={async (saved) => {
                    if (saved && workspaceView.current.project === pid)
                      chooseDecision(undefined);
                    return (await refreshWorkspace(pid))?.decision;
                  }}
                  ask={() => fresh(requests.review_campaign_decision)}
                  compare={() => go("Intervention impact")}
                />
              )}
              {page === "Intervention impact" &&
                active &&
                data.interventions && (
                  <Interventions
                    key={pid}
                    data={data.interventions}
                    decide={
                      data.decision?.status === "Draft"
                        ? (option) => {
                            chooseDecision({ project: pid, option });
                            go("Campaign decision");
                          }
                        : undefined
                    }
                    ask={() => fresh(requests.simulate_interventions)}
                  />
                )}
              {page === "Retrieval simulation" && active && data.simulation && (
                <Retrieval
                  key={pid}
                  data={data.simulation}
                  showRecord={showRecord}
                  ask={() => fresh(requests.simulate_retrieval)}
                />
              )}
              {page === "Shopper intent" &&
                active &&
                data.intent &&
                data.merchant && (
                  <ShopperIntent
                    key={pid}
                    project={pid}
                    readOnly={data.pilot}
                    data={data.intent}
                    revision={data.merchant.revision}
                    refresh={refreshCurrentWorkspace}
                    ask={() => fresh(requests.interpret_shopper_intent)}
                  />
                )}
              {page === "Discoverability" &&
                active &&
                data.experiment &&
                data.merchant && (
                  <Discoverability
                    key={pid}
                    project={pid}
                    readOnly={data.pilot}
                    data={data.experiment}
                    revision={data.merchant.revision}
                    refresh={refreshCurrentWorkspace}
                    showRecord={showRecord}
                    ask={() => fresh(requests.compare_discoverability)}
                  />
                )}
              {page === "Commerce protocols" &&
                active &&
                data.protocols &&
                data.merchant && (
                  <Protocols
                    key={pid}
                    project={pid}
                    readOnly={data.pilot}
                    data={data.protocols}
                    revision={data.merchant.revision}
                    refresh={refreshCurrentWorkspace}
                    merchant={() => go("Merchant readiness")}
                    ask={() => fresh(requests.inspect_commerce_protocols)}
                  />
                )}
              {page === "Merchant readiness" && active && data.merchant && (
                <Merchant
                  key={pid}
                  project={data.pilot ? undefined : pid}
                  data={data.merchant}
                  saved={() => void refreshWorkspace(pid)}
                  research={
                    data.research
                      ? () => fresh(data.research!, "research")
                      : undefined
                  }
                  ask={() => fresh(requests.inspect_merchant_readiness)}
                  simulate={
                    data.pilot
                      ? undefined
                      : () => {
                          setEvalView("storefront");
                          go("Evaluation");
                        }
                  }
                  discuss={() => fresh(requests.simulate_storefront)}
                />
              )}
              {page === "Competitors" && active && data.competition && (
                <Competition
                  data={data.competition}
                  showRecord={showRecord}
                  merchant={() => go("Merchant readiness")}
                  impact={
                    data.interventions
                      ? () => go("Intervention impact")
                      : undefined
                  }
                  ideas={showHypotheses}
                  onTab={selectHypotheses}
                  ask={(ideas) =>
                    fresh(
                      ideas
                        ? requests.propose_hypotheses
                        : requests.compare_competitors,
                    )
                  }
                />
              )}
              {page === "Evidence" && (
                <Evidence data={data} open={() => showSlot(slot)} />
              )}
              {page === "Capture queue" && active && hasResponseView && (
                <Suspense
                  fallback={<p role="status">Loading capture queue…</p>}
                >
                  <Responses
                    key={pid}
                    data={data}
                    initial={slot}
                    recordSlot={recordSlot}
                    clearRecord={() => setRecordSlot("")}
                    chooseSlot={(id) => {
                      setSlot(id);
                      if (
                        Object.hasOwn(data.plan, id) &&
                        scan.step === "project"
                      )
                        setScan({ ...scan, shopper: data.plan[id].case });
                    }}
                    history={records}
                    showHistory={setRecords}
                    platforms={() => go("AI platforms")}
                    refresh={refreshCurrentWorkspace}
                    discover={() => go("Digital coverage")}
                    inspect={() => fresh(requests.inspect_responses)}
                  />
                </Suspense>
              )}
              {page === "Capture queue" && (!active || !hasResponseView) && (
                <>
                  <button onClick={() => go("Evidence")}>
                    <ArrowLeft /> Evidence
                  </button>
                  {active && guidedSlot ? (
                    evidencePanel(slot, true)
                  ) : active && data.plan[slot] && !data.pilot ? (
                    <Queue
                      key={pid}
                      data={data}
                      id={slot}
                      setId={setSlot}
                      refresh={refreshCurrentWorkspace}
                    />
                  ) : (
                    <p>
                      {active
                        ? "Open the project brief to check the planned questions and available sources."
                        : "Activate AI Visibility to review answers."}
                    </p>
                  )}
                </>
              )}
              {page === "Project brief" && (
                <>
                  <h1>{project.name}</h1>
                  {active && <EvidenceScope data={data} />}
                  {active &&
                    guidedEvidence &&
                    evidencePanel(evidenceQuestion?.slot)}
                  {active && (
                    <button
                      className="primary"
                      onClick={() => go("AI platforms")}
                    >
                      Shopper platforms <ArrowUpRight />
                    </button>
                  )}
                  {active && (
                    <button
                      className="primary"
                      onClick={() =>
                        fresh(data.objectives.question, "objectives")
                      }
                    >
                      Prioritise research questions <ArrowUpRight />
                    </button>
                  )}
                  {active && data.discovery.selection && (
                    <button
                      className="primary"
                      onClick={() =>
                        fresh(data.discovery.selection!, "selection")
                      }
                    >
                      Select research sources <ArrowUpRight />
                    </button>
                  )}
                  {active && data.research && (
                    <button
                      className="primary"
                      onClick={() => fresh(data.research!, "research")}
                    >
                      Research live product links <ArrowUpRight />
                    </button>
                  )}
                  {active && !data.pilot && (
                    <button
                      className="primary"
                      onClick={() => fresh(requests.autonomous, true)}
                    >
                      Plan and run campaign checks <ArrowUpRight />
                    </button>
                  )}
                  {active && (
                    <button
                      className="primary"
                      onClick={() => fresh(requests.orchestrate_campaign)}
                    >
                      Review campaign in chat <ArrowUpRight />
                    </button>
                  )}
                  {data.strategy && (
                    <>
                      <p>{data.strategy.goal}</p>
                      {active && (
                        <button
                          className="primary"
                          onClick={() => go("Digital coverage")}
                        >
                          Explore digital coverage <ArrowUpRight />
                        </button>
                      )}
                      <h3>Campaign execution plan</h3>
                      <StrategyView plan={data.strategy} />
                      <button
                        className="primary"
                        onClick={() => fresh(requests.plan_campaign)}
                      >
                        Discuss the plan <ArrowUpRight />
                      </button>
                      {(!!data.strategy.slots ||
                        !!Object.keys(data.tasks).length) && (
                        <button onClick={() => go("Capture queue")}>
                          Review queue
                        </button>
                      )}
                      <h3>Confirmed brief</h3>
                    </>
                  )}
                  {Object.entries(data.knowledge.brief).map(([k, v]) => (
                    <p key={k}>
                      <small>{k}</small>
                      {v || "No objective provided."}
                    </p>
                  ))}
                  {data.campaign.library && (
                    <details>
                      <summary>
                        Workspace knowledge · v{data.campaign.library.version}
                      </summary>
                      <PinnedKnowledge pin={data.campaign.library} />
                    </details>
                  )}
                  {data.campaign.documents.map((doc, i) => (
                    <details key={i}>
                      <summary>{doc.title}</summary>
                      <p className="response">{doc.text}</p>
                    </details>
                  ))}
                  {!!data.knowledge.sources.length && (
                    <>
                      <h3>
                        Product sources{" "}
                        {data.knowledge.as_of && "· " + data.knowledge.as_of}
                      </h3>
                      <Sources items={data.knowledge.sources} />
                    </>
                  )}
                  <h3>Shopper profiles</h3>
                  {Object.values(data.campaign.profiles).map((p) => (
                    <p key={p.label}>
                      {p.label} · {p.expected}
                    </p>
                  ))}
                  <button
                    className="primary"
                    onClick={() => downloadCampaign(data.campaign)}
                  >
                    Export campaign JSON
                  </button>
                  <p className="sub">
                    Includes project reference documents. Chats and reviewed
                    answers stay in this workspace.
                  </p>
                </>
              )}
            </div>
          )}
        </div>
        {questionInFlight && !pending && (
          <p className="measure sub" role="status">
            A question is running in {questionInFlight.projectName}. You can
            send messages or switch projects once it finishes.
          </p>
        )}
        {page === "Chat" && !start && (
          <div className="measure dock">{composer}</div>
        )}
        {error && (
          <button role="alert" onClick={() => setError("")}>
            {error}
            <X />
          </button>
        )}
        <footer>
          {data.pilot
            ? data.hosted
              ? "Private workspace · Saved"
              : "Private demo · Temporary session"
            : "Independent DEPT® interview prototype"}{" "}
          <span>·</span>{" "}
          {route === "offline"
            ? "Offline tools"
            : route === "personal"
              ? "Personal API credits"
              : "Your API credits"}
        </footer>
      </div>
      {modal !== "None" && (
        <Dialog
          title={
            modal === "Context"
              ? "Conversation settings"
              : modal === "Settings"
                ? "Profile and settings"
                : modal === "Model"
                  ? "Choose analyst model"
                  : modal
          }
          close={close}
        >
          {modal === "Projects" && (
            <>
              {projectRows}
              <button className="row" onClick={() => open("Knowledge base")}>
                Knowledge base
              </button>
              <button className="row" onClick={() => open("New project")}>
                <Plus />
                New project
              </button>
            </>
          )}
          {modal === "Knowledge base" && (
            <KnowledgeLibrary back={() => open("Projects")} />
          )}
          {modal === "Search chats" && (
            <>
              <input
                aria-label="Search"
                autoFocus
                placeholder={"Search in " + project.name}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
              {chats.length ? chats : <p className="sub">No matching chats.</p>}
            </>
          )}
          {modal === "New project" &&
            (setup.advanced ? (
              <>
                <button onClick={() => setSetup({ ...setup, advanced: false })}>
                  <ArrowLeft />
                  Guided setup
                </button>
                <Onboarding
                  templates={data.templates}
                  created={(id) => navigate(id, "")}
                />
              </>
            ) : (
              <Planner
                initial={setup.initial}
                platform={setup.platform}
                example={setup.example}
                manual={() => setSetup({ ...setup, advanced: true })}
                created={(id) => navigate(id, "", false, "Project brief")}
              />
            ))}
          {modal === "Context" && (
            <>
              {Object.keys(data.campaign.profiles).length > 1 && (
                <label>
                  Shopper context
                  <select
                    value={contextBuyer}
                    disabled={
                      !!evidenceQuestion ||
                      typeof adaptive === "object" ||
                      adaptive === "guided" ||
                      adaptive === "platform"
                    }
                    onChange={(e) => setBuyer(e.target.value)}
                  >
                    {Object.entries(data.campaign.profiles).map(
                      ([id, { label }]) => (
                        <option key={id} value={id}>
                          {label}
                        </option>
                      ),
                    )}
                  </select>
                </label>
              )}
              <label>
                Answer view
                <select value={view} onChange={(e) => setView(e.target.value)}>
                  <option value="lead">Ecommerce lead</option>
                  <option value="analyst">Analyst · expand evidence</option>
                </select>
              </label>
              <p className="sub">
                {evidenceQuestion
                  ? "The approved question sets the shopper. Clear the question in the composer to choose another."
                  : "Naming a single shopper in your message updates the selection. Changes apply to the next message."}
              </p>
              <button className="primary" onClick={close}>
                Done
              </button>
            </>
          )}
          {modal === "Model" && (
            <ModelChooser
              data={data}
              models={models}
              route={route}
              connection={connection}
              select={(id, next) => {
                setConnection(next);
                setRoute(id);
                localStorage.setItem(
                  "preferredRoute",
                  id === "personal" ? "personal" : "offline",
                );
                close();
              }}
            />
          )}
          {modal === "Settings" && (
            <>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const n =
                    String(new FormData(e.currentTarget).get("name")).trim() ||
                    "Local admin";
                  localStorage.setItem("profile", n);
                  setName(n);
                  close();
                }}
              >
                <label>
                  Display name
                  <input name="name" defaultValue={name} maxLength={45} />
                </label>
                <p className="sub">
                  Single-user admin profile on this browser. Anyone with access
                  to this local workspace can see the projects and chats.
                </p>
                <button
                  type="button"
                  disabled={busy}
                  className="row"
                  onClick={() => open("Model")}
                >
                  <KeyRound />
                  Analyst model <ChevronRight />
                </button>
                <button
                  type="button"
                  className="row"
                  onClick={() => setLight(!light)}
                >
                  {light ? <Moon /> : <Sun />}Use {light ? "dark" : "light"}{" "}
                  theme
                </button>
                <button className="primary">Save profile</button>
              </form>
            </>
          )}
        </Dialog>
      )}
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
