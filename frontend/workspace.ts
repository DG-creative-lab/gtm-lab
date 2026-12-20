import type { CompetitionData } from "./plugins/ai_visibility/Competition";
import type { Campaign } from "./campaign";
type Project = {
  id: string;
  name: string;
  template: string;
  brief: string;
  active: boolean;
};
type Chat = {
  route?: Route | null;
  updated?: string;
  version?: string | null;
  id: string;
  title: string;
};
export type Route = "offline" | "personal" | "openai" | "openrouter";
export type Source = { id: string; label: string; claim: string; url: string };
type Row = {
  depth: string;
  current: string;
  proposed: string;
  additional: string[];
};
type Slot = { case: string; prompt: string; surface: string; repeat: number };
type Entry = {
  revision?: string;
  surface?: string;
  task?: string;
  reason?: string;
  catalogue?: string;
  matches?: import("./plugins/ai_visibility/Responses").Match[];
  slot: string;
  origin: string;
  prompt: string;
  text: string;
  observed_at: string;
  setup?: string;
  conditions?: { session: string; settings: string };
  review: { label: string; note: string; source?: string };
  representation?: string;
  location?: string;
  gl?: string;
  hl?: string;
  sources?: string[];
};
export type Count = {
  surface: string;
  case: string;
  shopper?: string;
  reviewed: number;
  planned: number;
  labels: Record<string, number>;
};
export type Strategy = {
  goal: string;
  steps: [string, string][];
  inventory: [string, string][];
  tracks: { name: string; method: string; hypothesis: string }[];
  missing: string[];
  slots: number;
  question: string;
  outcome: string;
};
export type Report = {
  occasions?: import("./plugins/ai_visibility/Occasions").OccasionData;
  contentExperiment?: import("./plugins/ai_visibility/ContentExperiment").ExperimentData;
  citations?: import("./plugins/ai_visibility/VariantCitations").CitationData;
  impact?: import("./plugins/ai_visibility/CommercialImpact").ImpactData;
  repair?: import("./plugins/ai_visibility/BlendRepair").RepairData;
  diagnosis?: import("./plugins/ai_visibility/Diagnosis").DiagnosisData;
  probe?: import("./plugins/ai_visibility/VariantProbe").ProbeData | null;
  reassessment?:
    import("./plugins/ai_visibility/Reassessment").ReassessmentData | null;
  replication?:
    import("./plugins/ai_visibility/Replication").ReplicationData | null;
  comparison?: import("./plugins/ai_visibility/Recommendations").Comparison;
  programme?: import("./plugins/ai_visibility/Programme").ProgrammeData;
  agenda?: import("./plugins/ai_visibility/Objectives").Priority[];
  goal?: string;
  catalogue?: string;
  site?: string;
  basis?: string;
  objective?: string;
  gap?: number;
  added?: Record<string, string>;
  url?: string;
  at?: string;
  target?: string;
  digest?: string;
  offer?: {
    sku: string;
    group: string;
    link: string;
    stock: string;
    price: string;
    currency: string;
  };
  decision?: string;
  stage?: string;
  leading?: {
    signal: string;
    title: string;
    tasks: string[];
    records?: { task: string; slot: string }[];
    rival: string;
    stop: string;
  };
  workflow?: import("./plugins/ai_visibility/Orchestration").Workflow;
  candidates?: import("./plugins/ai_visibility/Candidates").CandidateData;
  validation?: import("./plugins/ai_visibility/Validation").ValidationData;
  simulation?: import("./plugins/ai_visibility/Retrieval").Simulation;
  intent?: import("./plugins/ai_visibility/ShopperIntent").Intent;
  experiment?: import("./plugins/ai_visibility/Discoverability").Experiment;
  protocols?: import("./plugins/ai_visibility/Protocols").ProtocolData;
  merchant?: import("./plugins/ai_visibility/Merchant").MerchantData;
  competition?: CompetitionData;
  matches?: string[];
  campaign_evidence?: boolean;
  response_task?: string;
  queries?: Record<string, string>;
  shortlists?: { label: string; prompt: string; products: string[] }[];
  strategy?: Strategy;
  title: string;
  answer: string;
  rows?: Row[];
  copy?: string[];
  sources?: Source[];
  slot?: string;
  prompt?: string;
  setup?: string;
  conditions?: { session: string; settings: string };
  currency?: string;
  offers?: {
    id: string;
    product: string;
    pence?: number;
    price_minor?: number;
  }[];
  brief?: Record<string, string>;
  owner?: string;
};
export type SkillLoad = { id: string; label: string; tool: string | null };
export type ModelCall = {
  step: number;
  elapsed_ms: number;
  model: string | null;
  input: number | null;
  output: number | null;
  cached: number | null;
  reasoning: number | null;
  summary?: string;
};
export type Feedback = {
  seq: number;
  verdict: "revise" | "ready" | "clear";
  lesson: string | null;
};
export type EvaluationRecord = {
  version: string;
  workflow: Record<string, boolean>;
  steps: { kind: string; label: string; ms: number }[];
  output: {
    version?: string;
    state: string;
    rules?: { setup: string; stop: string; review: string };
    action?: string;
    notes: string[];
    lessons: Record<string, string>;
  };
};
export type EvidenceQuestion = { slot: string; revision: string };
export type ProcedureChoice = {
  task: string;
  title: string;
  revision: number;
  digest: string;
};
export type Run = {
  feedback?: Feedback;
  id: string;
  pending_turn?: { mode: "chat" | "autonomous"; route: Route };
  question: {
    text: string;
    case: string;
    view: string;
    evidence?: EvidenceQuestion;
    procedure_digest?: string;
  };
  result?: {
    plugin?: string;
    autonomy?: import("./plugins/ai_visibility/Autonomous").Autonomy;
    evaluation?: EvaluationRecord;
    reminders?: Record<string, string>;
    commentary?: string;
    procedure_choices?: ProcedureChoice[];
    procedure_match?: string;
    procedure?: {
      title: string;
      revision: number;
      sku: string | null;
      owner_team?: string;
    };
    proposal?: import("./plugins/ai_visibility/Procedures").Proposal;
    checklist?: import("./plugins/ai_visibility/Procedures").Proposal["draft"];
    route?: Route;
    model?: string;
    origin: string;
    status: string;
    message?: string;
    skills?: SkillLoad[];
    calls?: ModelCall[];
    events: { tool: string; result: Report }[];
    report?: Report;
  };
};
export type Workspace = {
  contentReview?:
    import("./plugins/ai_visibility/ContentExperiment").SavedReview | null;
  probe?: import("./plugins/ai_visibility/VariantProbe").ProbeData | null;
  reassessment?:
    import("./plugins/ai_visibility/Reassessment").ReassessmentData | null;
  replication?:
    import("./plugins/ai_visibility/Replication").ReplicationData | null;
  comparison?: import("./plugins/ai_visibility/Recommendations").Comparison;
  platforms: string[];
  recent_research: string | null;
  continuation: import("./plugins/ai_visibility/Programme").Checkpoint | null;
  objectives: { programme: string; question: string; snapshot: string };
  research?: string | null;
  decision: import("./plugins/ai_visibility/Decision").DecisionData | null;
  interventions: import("./plugins/ai_visibility/Interventions").Impact | null;
  candidates: import("./plugins/ai_visibility/Candidates").CandidateData | null;
  validation:
    import("./plugins/ai_visibility/Validation").ValidationData | null;
  simulation: import("./plugins/ai_visibility/Retrieval").Simulation | null;
  intent: import("./plugins/ai_visibility/ShopperIntent").Intent | null;
  experiment:
    import("./plugins/ai_visibility/Discoverability").Experiment | null;
  protocols: import("./plugins/ai_visibility/Protocols").ProtocolData | null;
  merchant: import("./plugins/ai_visibility/Merchant").MerchantData | null;
  competition: CompetitionData | null;
  tasks: Record<string, import("./plugins/ai_visibility/Responses").Task>;
  discovery: import("./plugins/ai_visibility/Discovery").Board;
  strategy: Strategy | null;
  checks: {
    total: number;
    checked: number;
    workflow: number;
    flags: number;
    ready: number;
    revise: number;
    recent: {
      chat: string;
      title: string;
      created: string;
      status: string;
      state: string;
      verdict: string | null;
      id: string;
    }[];
  };
  campaign: Campaign;
  projects: Pick<Project, "id" | "name">[];
  project: Project;
  chats: Chat[];
  personal: boolean;
  pilot?: boolean;
  hosted?: boolean;
  default_project: string;
  templates: Record<string, string>;
  model: { name: string; openai: string; openrouter: string };
  plugin: {
    id: string;
    name: string;
    description: string;
    version: number;
    skills: { id: string; label: string; description: string }[];
  };
  tools: { id: string; label: string; description: string; skill: string }[];
  plan: Record<string, Slot>;
  revision: string;
  experiments?: import("./plugins/ai_visibility/CampaignEvidence").Trial[];
  entries: Entry[];
  history: Run[];
  knowledge: {
    as_of: string;
    sources: Source[];
    brief: Record<string, string>;
  };
  recorded?: { guided: number; occasions: number | null } | null;
  coverage: { reviewed: number; planned: number; rows: Count[] };
};
// A saved tab cannot carry a draft into a subsequent reviewer's workspace.
export const pageToken = document.querySelector<HTMLMetaElement>(
  'meta[name="gtm-page"]',
)?.content;
if (pageToken) {
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) window.location.reload();
  });
}

export async function workspaceFetch(url: string, options: RequestInit = {}) {
  if (!pageToken) return fetch(url, options);
  const target = new URL(url, window.location.href);
  if (
    target.origin !== window.location.origin ||
    !target.pathname.startsWith("/api/")
  )
    throw new Error("Expected a workspace request.");
  const headers = new Headers(options.headers);
  headers.set("X-GTM-Page", pageToken);
  const response = await fetch(url, { ...options, headers, redirect: "error" });
  if (response.status === 401) window.location.replace("/login");
  return response;
}

export const post = (url: string, data: unknown) =>
  workspaceFetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
