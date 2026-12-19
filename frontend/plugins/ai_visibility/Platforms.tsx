import {
  ArrowRight,
  Plus,
  MessageSquareText,
  ArrowUpRight,
} from "lucide-react";
import { VariantProbe } from "./VariantProbe";
import { Reassessment } from "./Reassessment";
import { Replication } from "./Replication";
import { Recommendations } from "./Recommendations";
import type { Workspace } from "../../workspace";

const methods: Record<string, string> = {
  "ChatGPT Search":
    "Run the question in a fresh search chat. Paste the first answer and product links for review.",
  "Meta Muse":
    "Use an authorised Muse session. Record memory and connected services, then paste the redacted answer.",
  "Google AI Overviews":
    "Check the UK search panel or import a SerpApi report. Record missing panels separately.",
  "Google AI Mode":
    "Review the first answer in AI Mode or use a separate SerpApi report.",
  "ChatGPT Dots":
    "Private study only. Obtain permission and disclose the research before sending a fictional task.",
};
export function methodFor(name: string, reports = false) {
  if (!reports && name.startsWith("Google"))
    return name === "Google AI Mode" ? "Manual capture" : "Separate study";
  if (name === "Google AI Mode") return "Manual or SerpApi";
  if (name === "Google AI Overviews") return "Panel or SerpApi";
  if (name === "ChatGPT Dots") return "Consent required";
  return "Manual capture";
}

export function Platforms({
  data,
  shopper,
  collect,
  analyse,
  compare,
  assess,
  choose,
  diagnose,
  repair,
  impact,
  citations,
  content,
  occasions,
  reconcile,
  refresh,
  created,
  plan,
  busy,
  comparisonRefresh,
  retryWorkspace,
}: {
  data: Workspace;
  shopper: string;
  collect: (id: string) => void;
  analyse: (name: string) => void;
  compare: () => void;
  assess: () => void;
  choose: () => void;
  diagnose: () => void;
  repair: () => void;
  impact: () => void;
  citations: () => void;
  content: () => void;
  occasions: () => void;
  reconcile: () => void;
  refresh: () => Promise<void>;
  created: (id: string) => Promise<void>;
  plan: (name: string) => void;
  busy: boolean;
  comparisonRefresh?: "pending" | "failed";
  retryWorkspace?: () => void;
}) {
  const tasks = Object.entries(data.tasks);
  const reports = !!data.merchant && !data.pilot;
  const active = new Set([
    ...tasks.map(([, t]) => t.surface),
    ...Object.values(data.plan).map((t) => t.surface),
    ...(data.strategy?.tracks.map((t) => t.name) ?? []),
  ]);
  const platforms = [...new Set([...data.platforms, ...active])].sort(
    (a, b) => Number(active.has(b)) - Number(active.has(a)),
  );
  return (
    <section className="lead sourceBoard" aria-label="AI platforms">
      <div className="ldKicker">Project evidence · {data.project.name}</div>
      <h1>AI platforms</h1>
      <p>
        Approving a brief prepares questions locally. Only a saved result adds
        evidence.{" "}
        {data.project.id === data.default_project &&
          data.project.template === "grind" &&
          "The guided case uses four recorded ChatGPT Search answers outside this baseline."}
      </p>
      <button className="ldText" disabled={busy} onClick={() => plan("")}>
        Choose platforms for a new project <ArrowRight />
      </button>
      {comparisonRefresh ? (
        <div role={comparisonRefresh === "failed" ? "alert" : "status"}>
          <p>
            {comparisonRefresh === "pending"
              ? "Checking current project evidence. Comparison checks are unavailable."
              : "Couldn’t refresh project evidence. Comparison checks remain unavailable."}
          </p>
          {comparisonRefresh === "failed" && retryWorkspace && (
            <button onClick={retryWorkspace}>Retry workspace refresh</button>
          )}
        </div>
      ) : (
        <>
          {data.replication && (
            <Replication
              key={data.project.id}
              data={data.replication}
              workspace={data}
              created={created}
              ask={busy ? undefined : assess}
              collect={collect}
            />
          )}
          {(data.campaign.replication?.factor === "occasion" ||
            data.project.id === data.default_project) && (
            <button className="ldText" disabled={busy} onClick={occasions}>
              <MessageSquareText size={16} /> Compare shopper occasions and
              blends
            </button>
          )}
          {data.replication?.frozen && (
            <button className="ldText" disabled={busy} onClick={content}>
              <MessageSquareText size={16} /> Product content and recommendation
              experiments
            </button>
          )}
          {data.reassessment && data.replication?.reviewed ? (
            <Reassessment
              key={data.project.id}
              data={data.reassessment}
              project={data.project.id}
              refresh={refresh}
              open={collect}
              ask={reconcile}
              busy={busy}
            />
          ) : null}
          {data.probe && data.replication?.reviewed ? (
            <VariantProbe
              data={data.probe}
              project={data.project.id}
              refresh={refresh}
              ask={choose}
              diagnose={diagnose}
              repair={repair}
              impact={impact}
              citations={citations}
              busy={busy}
              key={data.probe.basis}
            />
          ) : null}
          {data.comparison &&
            data.comparison.platforms.length >= 2 &&
            (data.comparison.reviewed ? (
              data.replication?.rounds ? (
                <details>
                  <summary>
                    Review all answers, including excluded rounds
                  </summary>
                  <p>
                    The original comparison includes all matched answers
                    regardless of session or order. Use the replication results
                    above for estimates.
                  </p>
                  <Recommendations
                    data={data.comparison}
                    ask={compare}
                    busy={busy}
                  />
                </details>
              ) : (
                <Recommendations
                  data={data.comparison}
                  ask={compare}
                  busy={busy}
                />
              )
            ) : (
              <p>
                Review the same question on each planned platform to compare
                first picks and verified offers here.
              </p>
            ))}
        </>
      )}
      <ol className="sourceFlow">
        <li>
          <b>01 · Choose</b>Pick platforms in Review scope.
        </li>
        <li>
          <b>02 · Collect</b>Ask the approved question in each selected
          platform.
        </li>
        <li>
          <b>03 · Review</b>Check the answer and links before counting it.
        </li>
      </ol>
      <p className="smallSource">
        The chat model explains evidence. Selecting it never runs a shopper
        search.{" "}
        {(data.pilot && !data.hosted) || data.campaign.replication
          ? "Provider samples and exploratory answers stay separate from planned reviews."
          : "Open Project brief to run a separate OpenRouter experiment or compare two versions of product copy."}
      </p>
      {platforms.map((name) => {
        const group = tasks.filter(([, t]) => t.surface === name);
        const configured = active.has(name);
        const planned = group.filter(([, t]) => t.track === "Planned");
        const forShopper = planned.filter(
          ([key]) => data.plan[key]?.case === shopper,
        );
        const generated = group.filter(
          ([, t]) => !["Planned", "Validation"].includes(t.track),
        );
        const rows = data.entries.filter(
          (e) => (e.surface || data.plan[e.slot]?.surface) === name,
        );
        const counts = data.coverage.rows.filter((c) => c.surface === name);
        const count = (k: "planned" | "reviewed") =>
          counts.reduce((n, c) => n + c[k], 0);
        const next = (items: typeof group) =>
          items.find(
            ([k]) => !rows.some((r) => r.slot === k || r.slot === "field:" + k),
          ) || items[0];
        const personalPlatform = name === "ChatGPT Dots";
        const exploratory = rows.filter(
          (r) => r.origin === "exploration" && r.revision === data.revision,
        ).length;
        const validation = rows.filter((r) => r.origin === "validation").length;
        const google =
          name === "Google AI Mode" || name === "Google AI Overviews";
        return (
          <article key={name} aria-label={name} className="sourceItem">
            <div>
              <div className="ldKicker">
                {configured ? "In this project" : "Available for a new project"}{" "}
                · {methodFor(name, reports)}
              </div>
              <h3>{name}</h3>
              <p>
                {google && !reports
                  ? name === "Google AI Mode"
                    ? "Record the first answer in AI Mode manually."
                    : "Keep search panels in a separate study."
                  : methods[name] ||
                    "Review the questions in your approved plan."}
              </p>
              {google && reports && (
                <small>
                  Import UK English JSON or choose a live search with your key ·{" "}
                  {name === "Google AI Mode" ? "1 request" : "up to 2 requests"}
                </small>
              )}
              {configured && (
                <p className="sourceCounts">
                  {count("planned")
                    ? count("reviewed") +
                      " / " +
                      count("planned") +
                      " planned answers reviewed"
                    : "Separate study · no planned answers"}{" "}
                  · {exploratory} / {generated.length}{" "}
                  {personalPlatform ? "personal cases" : "exploratory answers"}
                  {google &&
                    " · " +
                      rows.filter((r) => r.origin === "serpapi").length +
                      " provider samples"}
                  {validation > 0 && " · " + validation + " validation records"}
                  {forShopper.some(
                    ([k]) => !rows.some((r) => r.slot === k),
                  ) && (
                    <>
                      <br />
                      Next planned question for{" "}
                      {data.campaign.profiles[shopper].label}
                    </>
                  )}
                </p>
              )}
              {configured && !group.length && (
                <small>
                  This platform has no approved question. Check the project
                  brief before collecting answers.
                </small>
              )}
            </div>
            <div className="sourceControls">
              {planned.length > 0 && (
                <button
                  className="ldPrimary"
                  onClick={() =>
                    collect(
                      next(
                        !data.replication?.rounds && forShopper.length
                          ? forShopper
                          : planned,
                      )[0],
                    )
                  }
                >
                  Planned questions <ArrowRight />
                </button>
              )}
              {generated.length > 0 && (
                <button
                  className={planned.length ? "ldText" : "ldPrimary"}
                  onClick={() => collect(next(generated)[0])}
                >
                  {personalPlatform
                    ? "Personal questions"
                    : "Exploratory questions"}{" "}
                  <ArrowRight />
                </button>
              )}
              {group.length > 0 && data.platforms.includes(name) && (
                <button
                  className="ldText"
                  disabled={busy}
                  onClick={() => analyse(name)}
                >
                  <MessageSquareText />
                  Ask about {name}
                </button>
              )}
              {data.platforms.includes(name) && !configured && (
                <button
                  className="ldText"
                  disabled={busy}
                  onClick={() => plan(name)}
                >
                  <Plus />
                  Plan with {name}
                </button>
              )}
            </div>
          </article>
        );
      })}
      <div className="ldNote">
        <strong>Change the platform mix</strong>
        <p>
          A new plan keeps this project’s questions and results intact. Review
          your choices before creating it.
        </p>
        <button className="ldText" disabled={busy} onClick={() => plan("")}>
          Start another plan <ArrowUpRight />
        </button>
      </div>
    </section>
  );
}
