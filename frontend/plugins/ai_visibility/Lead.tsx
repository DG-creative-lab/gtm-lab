import { workspaceFetch } from "../../workspace";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  ArrowLeft,
  ChevronDown,
  Download,
  MessageSquareText,
  Link2,
  Check,
  TriangleAlert,
} from "lucide-react";
import type { Workspace } from "../../workspace";
import type { Workflow } from "./Orchestration";
import { labels } from "./study";
import "./lead.css";

type Sample = {
  questions: {
    pair: number;
    prompt: string;
    home: boolean;
    at: string;
    products: { name: string; url: string; target: boolean }[];
  }[];
  links: {
    url: string;
    answer: string;
    digest: string;
    target: string;
    at: string;
  }[];
  protocol: string;
  retailer: string;
  feed: string;
};
type Review = {
  title: string;
  answer: string;
  slot?: string;
  prompt?: string;
  response_task?: string;
  workflow: Workflow;
};
type LeadData = {
  project: string;
  case: string;
  review: Review;
  example: Sample | null;
  warning: string | null;
};
type Section = "shortlist" | "link" | "decision" | "project";
export type LeadLocation = {
  step: Section;
  pair: number;
  scenario: number;
  shopper: string;
};
export function leadLocation(params = new URLSearchParams()): LeadLocation {
  const step = params.get("lead") || params.get("backTo");
  return {
    step:
      step === "project" || step === "link" || step === "decision"
        ? step
        : "shortlist",
    scenario:
      params.get("scenario") === "shared"
        ? 1
        : params.get("scenario") === "decaf"
          ? 2
          : 0,
    pair: params.get("pair") === "2" ? 2 : 1,
    shopper: params.get("shopper") || "",
  };
}
type Destination =
  | "AI platforms"
  | "Campaign decision"
  | "Project brief"
  | "Evidence"
  | "Merchant readiness"
  | "Digital coverage"
  | "Competitors"
  | "Intervention impact";
type Controls = {
  data: Workspace;
  location: LeadLocation;
  change: (location: LeadLocation) => void;
  open: (destination: Destination) => void;
  capture: (slot: string) => void;
  showRecord: (slot: string) => void;
  askCase: () => void;
  occasions: () => void;
  discuss: (question: "review" | "priorities", shopper: string) => void;
  resume: (chat: string) => void;
  busy: boolean;
};

const steps = [
  ["shortlist", "Shortlist"],
  ["link", "Buying link"],
  ["decision", "Decision"],
] as const;
const date = (at: string) =>
  new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(at));
const explain =
  "Four first answers from one day cannot establish a visibility rate or explain why ChatGPT chose a brand.";

function Shortlist({
  sample,
  pair,
  setPair,
}: {
  sample: Sample;
  pair: number;
  setPair: (pair: number) => void;
}) {
  const questions = sample.questions
    .filter((q) => q.pair === pair)
    .sort((a, b) => Number(a.home) - Number(b.home));
  const hits = sample.questions.filter((q) =>
    q.products.some((p) => p.target),
  ).length;
  return (
    <>
      <div className="ldKicker">
        ChatGPT Search · {date(sample.questions[0].at)} · Recorded answers
      </div>
      <h2>
        Grind appeared in{" "}
        <em>
          {hits} of {sample.questions.length}
        </em>{" "}
        shortlists.
      </h2>
      <p>
        The only mention came after supper with home composting. These four
        answers from one day cannot establish a visibility rate.
      </p>
      <div className="ldLine ldPair">
        <strong>Compare wording · 2 answers per pair</strong>
        <div className="ldSwitch" role="group" aria-label="Question wording">
          {["After supper", "Evening coffee"].map((name, i) => (
            <button
              key={name}
              aria-pressed={pair === i + 1}
              onClick={() => setPair(i + 1)}
            >
              {name}
            </button>
          ))}
        </div>
      </div>
      <div className="ldCompare" key={pair} aria-live="polite">
        {questions.map((q) => (
          <div key={q.at}>
            <h3>
              {q.home ? "With home composting" : "No composting preference"}
            </h3>
            <ol>
              {q.products.map((p, i) => (
                <li key={p.url} className={p.target ? "ldTarget" : ""}>
                  <a
                    href={p.url}
                    target="_blank"
                    rel="noreferrer"
                    title={"Open product page · " + p.name}
                  >
                    <span>{i + 1}</span>
                    <b>{p.name}</b>
                    <ArrowUpRight />
                  </a>
                </li>
              ))}
            </ol>
            <details>
              <summary>
                Exact question <ChevronDown />
              </summary>
              <p>{q.prompt}</p>
              <small>First answer · {q.at.slice(11, 16)} UTC</small>
            </details>
          </div>
        ))}
      </div>
      <div className="ldNote" aria-live="polite">
        <strong>
          {pair === 1
            ? "Grind ranked second with the preference."
            : "The same preference produced a different shortlist."}
        </strong>{" "}
        {pair === 1
          ? "The Grind recommendation linked to a page shared by several blends."
          : "Grind was absent from both lists. The composting preference alone cannot explain its appearance."}
      </div>
      <details className="ldQuestion">
        <summary>
          How much can we conclude? <ChevronDown />
        </summary>
        <p>
          {sample.protocol} We kept the first three organic products in display
          order. {explain} These are extracts from the validation study and stay
          separate from the project baseline.
        </p>
      </details>
    </>
  );
}

function BuyingLink({ sample }: { sample: Sample }) {
  const hit = sample.questions.find((q) => q.products.some((p) => p.target))!;
  return (
    <>
      <div className="ldKicker">
        Grind product pages · {date(sample.links[0].at)} · Saved HTML
      </div>
      <h2>
        The shared link pointed to <em>regular House.</em>
      </h2>
      <p>
        ChatGPT named House Decaf. The next day, both pages listed that offer,
        but their buy links selected different blends in the page code.
      </p>
      <details className="caseOrigin">
        <summary>
          Source · ChatGPT Search · {date(hit.at)} · After supper · Home
          composting · #2
        </summary>
        <p>{hit.prompt}</p>
        <p>
          Torrié came first, followed by Grind House Decaf. Neither evening
          coffee answer included Grind.
        </p>
      </details>
      <div className="ldLinks">
        {sample.links.map((row, i) => (
          <div key={row.url}>
            <div>
              <h3>
                <Link2 />
                {i ? "Decaf-specific link" : "Link in the recommendation"}
              </h3>
              <a href={row.url} target="_blank" rel="noreferrer">
                {row.url.replace("https://", "")} <ArrowUpRight />
              </a>
            </div>
            <div className={i ? "" : "ldWarn"}>
              {i ? <Check /> : <TriangleAlert />}
              <div>
                <b>{i ? "House Decaf" : "House"}</b>
                <small>{i ? "PODTRIAL-D" : "PODTRIAL-H"}</small>
              </div>
            </div>
          </div>
        ))}
      </div>
      <div className="ldNote">
        <strong>What the shopper saw is still unknown.</strong> JavaScript or a
        saved preference could change the selected blend after the page loads.
        No checkout was attempted.
      </div>
      <details className="ldQuestion">
        <summary>
          Inspect the source checks <ChevronDown />
        </summary>
        {sample.links.map((r) => (
          <div key={r.digest}>
            <p>{r.answer}</p>
            <small>
              {date(r.at)} · {r.at.slice(11, 19)} UTC · HTML SHA-256 {r.digest}
            </small>
          </div>
        ))}
        <p>
          {sample.feed}. This finding concerns the recorded pages only. Product
          links open the current site.
        </p>
      </details>
    </>
  );
}

const actions = [
  [
    "Unknown",
    "Request the submitted product URL and verify what opens in a clean browser and a returning session.",
  ],
  [
    "Shared URL",
    "Test the exact Decaf URL on a staging copy. Keep the product, price and availability fixed.",
  ],
  [
    "Decaf URL",
    "Trace where the variant was lost between the submitted URL and the displayed citation. Hold the feed edit.",
  ],
];
export function casePrompt(location: LeadLocation) {
  if (location.step === "link")
    return "Did the Grind link select the right blend for the shopper?";
  if (location.step === "decision")
    return location.scenario
      ? "If the feed contained the " +
          actions[location.scenario][0] +
          ", what should we test next?"
      : "What should the ecommerce lead test before changing the feed?";
  return location.pair === 2
    ? "Why was Grind absent from the evening coffee shortlists?"
    : "Does home composting explain Grind’s shortlist appearance?";
}
function DecisionStep({
  sample,
  scenario,
  select,
}: {
  sample: Sample;
  scenario: number;
  select: (index: number) => void;
}) {
  return (
    <>
      <div className="ldKicker">
        Proposed test · Ecommerce lead · Awaiting evidence
      </div>
      <h2>
        Verify the destination <em>before editing.</em>
      </h2>
      <p>
        The original question was whether Ocado should clarify machine
        compatibility. The only Grind recommendation led to Grind’s own site, so
        check that destination first. Hold the Ocado edit. Its listing check
        returned {sample.retailer}
      </p>
      <div className="ldLine ldPair">
        <strong>Which link could be in the feed?</strong>
        <div className="ldSwitch" role="group" aria-label="Hypothetical export">
          {actions.map(([name], i) => (
            <button
              key={name}
              aria-pressed={scenario === i}
              onClick={() => select(i)}
            >
              {name}
            </button>
          ))}
        </div>
      </div>
      <div className="ldNote" aria-live="polite">
        <strong>
          {scenario ? "Hypothetical next step" : "No export supplied"}
        </strong>
        <p>{actions[scenario][1]}</p>
      </div>
      <div className="ldRows">
        <div>
          <b>How to retest</b>
          <p>
            Compare the shared and exact links with no saved preference, regular
            House saved and Decaf saved. Reverse the order for six paired
            checks.
          </p>
        </div>
        <div>
          <b>When to stop</b>
          <p>
            Stop if the proposed link selects another blend or the regular House
            control breaks. Treat missing observations as inconclusive.
          </p>
        </div>
        <div>
          <b>What counts</b>
          <p>
            Advance to review only if the Decaf link passes all six checks and
            the shared link gets at least one wrong. Measure shortlist
            visibility separately with fresh, matched prompts.
          </p>
        </div>
      </div>
      <details className="ldQuestion">
        <summary>
          Should we increase visibility for every shopper? <ChevronDown />
        </summary>
        <p>
          No. The product guide covers Nespresso Original. For a Vertuo owner, a
          recommendation would be a fit error. When the machine is unknown, ask
          first.
        </p>
      </details>
      <button className="ldText" onClick={() => download(sample, scenario)}>
        <Download />
        Download case brief
      </button>
    </>
  );
}

function download(sample: Sample, scenario: number) {
  const lines = [
    "Grind UK · House Decaf ten-pack · Recorded case",
    "Ecommerce lead · Proposed investigation only",
    "Grind appeared in one of four recorded ChatGPT Search shortlists. " +
      explain,
    ...sample.questions.flatMap((q) => [
      q.at + " · " + q.prompt,
      ...q.products.map((p, i) => i + 1 + ". " + p.name + " · " + p.url),
    ]),
    ...sample.links.map((l) => l.at + " · " + l.url + "\n" + l.answer),
    sample.protocol,
    sample.feed,
    "Ocado listing check · " + sample.retailer,
    "This product fits Nespresso Original. A recommendation for Vertuo would be an error.",
    "The visible blend may change after loading. Hold the Ocado edit. Check the export and the visible selection first.",
    "Scenario for discussion only · " + actions[scenario].join(" · "),
    "Retest both links in both orders for fresh, saved House and saved Decaf sessions. Stop for any wrong proposed blend or regular House regression. Unknown results are inconclusive. Advance to review only if the Decaf URL passes all six checks and the shared URL gets at least one wrong. Visibility needs separate matched observations.",
  ];
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob([lines.join("\n\n")], { type: "text/plain;charset=utf-8" }),
  );
  link.download = "grind-uk-visibility-case.txt";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 2000);
}
function ProjectView({
  controls,
  review,
  shopper,
}: {
  controls: Controls;
  review: Review;
  shopper: string;
}) {
  const {
    data,
    location,
    change,
    open,
    discuss,
    capture,
    showRecord,
    resume,
    busy,
  } = controls;
  const flow = review.workflow,
    slot = review.slot || review.response_task || flow.baseline_task?.slot;
  const profile = data.campaign.profiles[shopper];
  const rows = flow.coverage || [];
  const canDecide =
    (flow.state === "review" || flow.state === "operator") && data.decision;
  const primary = canDecide
    ? { title: "Review staging decision", run: () => open("Campaign decision") }
    : slot
      ? { title: "Open next question", run: () => capture(slot) }
      : flow.state === "hold" && data.coverage.reviewed
        ? { title: "Review evidence", run: () => open("Evidence") }
        : { title: "Review project brief", run: () => open("Project brief") };
  return (
    <>
      {controls.data.project.id === controls.data.default_project &&
        controls.data.project.template === "grind" && (
          <p className="ldNote">
            The four recorded examples stay separate from this project’s{" "}
            {data.coverage.planned} planned answers. Counts below cover the
            selected shopper. A separate storefront review can use earlier
            observations.
          </p>
        )}
      <div className="ldLine ldProfile">
        <div>
          <div className="ldKicker">Project question</div>
          <h3>
            {data.campaign.brief.goal || "Define the decision for this project"}
          </h3>
        </div>
        <label>
          Shopper
          <select
            aria-label="Shopper"
            value={shopper}
            onChange={(e) =>
              change({ ...location, step: "project", shopper: e.target.value })
            }
          >
            {Object.entries(data.campaign.profiles).map(([id, p]) => (
              <option key={id} value={id}>
                {p.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="ldKicker">Campaign review · {flow.owner}</div>
      <h2>{review.title}</h2>
      <p>{review.answer}</p>
      {flow.dataset && <small>{flow.dataset}</small>}
      <div className="ldNote">
        <strong>Next action</strong>
        <p>{flow.action}</p>
        <div className="ldButtons">
          <button className="ldPrimary" onClick={primary.run}>
            {primary.title} <ArrowRight />
          </button>
          <button disabled={busy} onClick={() => discuss("review", shopper)}>
            <MessageSquareText />
            Discuss in chat
          </button>
        </div>
      </div>
      {rows.length > 0 && (
        <div className="ldCoverage">
          <div className="ldLine">
            <h3>{profile.label} · Planned answers</h3>
            <button className="ldText" onClick={() => open("Evidence")}>
              All evidence <ArrowUpRight />
            </button>
          </div>
          {rows.map((row) => (
            <div className="ldProgress" key={row.surface}>
              <span>{row.surface}</span>
              <progress
                max={row.planned}
                value={row.reviewed}
                aria-label={row.surface + " reviewed answers"}
              />
              <b>
                {row.reviewed} of {row.planned} reviewed
              </b>
              {!!row.reviewed && (
                <small>
                  {Object.entries(row.labels)
                    .map(([key, n]) => (labels[key] || key) + " · " + n)
                    .join(" / ")}
                </small>
              )}
            </div>
          ))}
          <small>
            Only reviewed answers to planned questions count here. Missing
            answers remain unknown.
          </small>
        </div>
      )}
      {slot && (
        <details className="ldQuestion">
          <summary>
            Next shopper question <ChevronDown />
          </summary>
          <p>
            {review.prompt ||
              flow.baseline_task?.prompt ||
              data.tasks[slot]?.prompt}
          </p>
          <button className="ldText" onClick={() => capture(slot)}>
            Open {slot} <ArrowUpRight />
          </button>
        </details>
      )}
      {flow.hypothesis && (
        <details className="ldQuestion">
          <summary>
            What else could explain this? <ChevronDown />
          </summary>
          <p>{flow.hypothesis.signal}</p>
          <p>{flow.hypothesis.rival}</p>
          <p>{flow.hypothesis.stop}</p>
          <div className="ldButtons">
            {flow.hypothesis.records
              ?.filter((record) =>
                data.entries.some((entry) => entry.slot === record.slot),
              )
              .map((record) => (
                <button
                  className="ldText"
                  key={record.slot}
                  onClick={() => showRecord(record.slot)}
                >
                  Open {record.task} <ArrowUpRight />
                </button>
              ))}
            {!flow.hypothesis.records?.some((record) =>
              data.entries.some((entry) => entry.slot === record.slot),
            ) && (
              <p>Run a new campaign review to link the supporting records.</p>
            )}
          </div>
        </details>
      )}
      <details className="ldQuestion">
        <summary>
          How was this decision reached? <ChevronDown />
        </summary>
        {flow.steps.map((s) => (
          <p key={s.tool}>
            <b>{s.label}</b> · {s.detail}
          </p>
        ))}
      </details>
      <div className="ldButtons">
        <button
          className="ldText"
          disabled={busy}
          onClick={() => discuss("priorities", shopper)}
        >
          Prioritise research questions <ArrowUpRight />
        </button>
        {data.recent_research && (
          <button
            disabled={busy}
            className="ldText"
            onClick={() => resume(data.recent_research!)}
          >
            Return to saved research <ArrowUpRight />
          </button>
        )}
        {data.merchant && (
          <button className="ldText" onClick={() => open("Merchant readiness")}>
            Merchant readiness <ArrowUpRight />
          </button>
        )}
        <button className="ldText" onClick={() => open("Digital coverage")}>
          Digital coverage <ArrowUpRight />
        </button>
      </div>
    </>
  );
}

export default function Lead(controls: Controls) {
  const { data, location, change } = controls;
  const shopper = Object.hasOwn(data.campaign.profiles, location.shopper)
    ? location.shopper
    : data.campaign.default_case;
  const [loaded, set] = useState<{ value: LeadData; workspace: Workspace }>();
  const [failed, fail] = useState<Workspace>();
  const [attempt, retry] = useState(0);
  const pid = data.project.id;
  useEffect(() => {
    const controller = new AbortController();
    fail(undefined);
    workspaceFetch(
      "/api/projects/" +
        encodeURIComponent(pid) +
        "/lead?case=" +
        encodeURIComponent(shopper),
      { signal: controller.signal, cache: "no-store" },
    )
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((r) => {
        if (r.project !== pid || r.case !== shopper) throw Error();
        if (!controller.signal.aborted) set({ value: r, workspace: data });
      })
      .catch(() => {
        if (!controller.signal.aborted) fail(data);
      });
    return () => controller.abort();
  }, [pid, shopper, attempt, data]);
  useEffect(() => {
    if (
      loaded?.workspace === data &&
      loaded.value.project === pid &&
      loaded.value.warning &&
      location.step !== "project"
    )
      change({ ...location, step: "project" });
  }, [loaded, data, location.step, pid]);
  if (failed === data)
    return (
      <div className="lead">
        <p role="alert">Couldn’t open the current project review.</p>
        <button onClick={() => retry(attempt + 1)}>Try again</button>
      </div>
    );
  if (
    !loaded ||
    loaded.workspace !== data ||
    loaded.value.project !== pid ||
    loaded.value.case !== shopper
  )
    return (
      <div role="status" className="lead">
        Checking the project evidence…
      </div>
    );
  const saved = loaded.value;
  const sample = saved.example;
  const step = sample ? location.step : "project";
  const showcase = step !== "project";
  const move = (step: Section) => change({ ...location, step });
  const brief = data.campaign.brief;
  return (
    <section className="lead" aria-label="AI visibility scan">
      <div className="ldLine ldTop">
        <div>
          <div className="ldKicker">
            AI visibility scan · {brief.market || "Market to confirm"}
          </div>
          <h1>
            {showcase ? "Grind House Decaf" : brief.brand || data.project.name}
          </h1>
          <p>{showcase ? "10 coffee pods · Nespresso Original" : brief.item}</p>
        </div>
        <div className="ldSwitch" role="group" aria-label="Evidence source">
          {sample && (
            <>
              <button aria-pressed={showcase} onClick={() => move("shortlist")}>
                Guided case
              </button>
              <button aria-pressed={!showcase} onClick={() => move("project")}>
                My project
              </button>
            </>
          )}
          <button
            className="ldSource"
            onClick={() => controls.open("AI platforms")}
          >
            AI platforms <ArrowUpRight />
          </button>
        </div>
      </div>
      {(sample || data.campaign.replication?.factor === "occasion") && (
        <button
          className="ldText"
          onClick={controls.occasions}
          disabled={controls.busy}
        >
          <MessageSquareText />
          {sample
            ? "Explore shopper occasions · Recorded study"
            : "Explore shopper occasions"}
        </button>
      )}
      {saved.warning && <p role="status">{saved.warning}</p>}
      {showcase && sample ? (
        <>
          <div className="ldSteps" role="group" aria-label="Case steps">
            {steps.map(([id, label], i) => (
              <button
                key={id}
                aria-current={step === id ? "step" : undefined}
                onClick={() => move(id)}
              >
                <span>0{i + 1}</span>
                {label}
              </button>
            ))}
          </div>
          <div key={step} className="ldBody">
            {step === "shortlist" ? (
              <Shortlist
                sample={sample}
                pair={location.pair}
                setPair={(pair) => change({ ...location, pair })}
              />
            ) : step === "link" ? (
              <BuyingLink sample={sample} />
            ) : (
              <DecisionStep
                sample={sample}
                scenario={location.scenario}
                select={(scenario) => change({ ...location, scenario })}
              />
            )}
            <div className="ldActions">
              {step !== "shortlist" && (
                <button
                  onClick={() =>
                    move(step === "decision" ? "link" : "shortlist")
                  }
                >
                  <ArrowLeft />
                  Back
                </button>
              )}
              <button
                className="ldAsk"
                disabled={controls.busy}
                onClick={controls.askCase}
              >
                <MessageSquareText />
                Ask about this case
              </button>
              <button
                className="ldPrimary"
                onClick={() =>
                  move(
                    step === "shortlist"
                      ? "link"
                      : step === "link"
                        ? "decision"
                        : "project",
                  )
                }
              >
                {step === "shortlist"
                  ? location.pair === 2
                    ? "See the link from After supper"
                    : "Trace the Grind link"
                  : step === "link"
                    ? "Choose the next test"
                    : "Review my project"}
                <ArrowRight />
              </button>
            </div>
          </div>
        </>
      ) : (
        <div className="ldBody ldProject">
          <ProjectView
            controls={controls}
            review={saved.review}
            shopper={shopper}
          />
        </div>
      )}
    </section>
  );
}
