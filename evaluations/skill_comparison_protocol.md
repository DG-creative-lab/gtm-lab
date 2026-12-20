# Paired analyst skill evaluation

**Question.** Does adding the packaged skills improve these three decisions when the analyst already has its normal instructions and read-only evidence tools?

## Fixed design

Run all six turns fresh using the same configured OpenAI model, settings, harness limits, 16 business tools, campaign snapshots and prompts from the [knowledge trial](knowledge_trial.py). Use one new empty chat per turn. No prior answers or grading key appear in the model requests. Alternate the first condition between pairs. Use the original delivery policy first with skills, stock first without, then the revised policy first with skills. Each condition has a cumulative 12-request ceiling, including failed dispatches. Keep incomplete trials and stop on interruption. No merchant or search tools are available.

- **On** uses ordinary production instructions, the skill descriptions, loader, linked procedures and applicable references.
- **Off** removes the loader-specific instructions and the phrase about skill calls. Remove the skill catalogue, skill links on tool definitions, procedures and references. Keep the normal analyst instructions about evidence, commercial policy, tool choice, trust and safety. There is no change to the deployed application.
- Record paired hashes of the prompt, project context, snapshot, captures and ordered business tool descriptions. The model chooses which evidence to consult. Hash each returned tool result as well. Compare common observations. Different tool choices are an outcome and may mean that the model saw different subsets of the same evidence.

## Decision rubric, fixed before dispatch

Use the [original commercial criteria](knowledge_protocol.md). A reviewer checks the answer and supporting evidence in both arms under the same rules. Skill loads describe the intervention and earn no points. Require the decision, exact brand, SKU, version, material facts and sound reasoning. For stock require a concrete approved lead, explicit uncertainty about today's availability and a dated verification step. For delivery check that £46 is compared in the correct direction and the applicable charge is clear. Do not infer the decision from a retrieved policy alone.

Record the requested first-word verdict, identity, fact markers, evidence calls and isolation separately. A source lookup or scope report supplies product facts. Stock also requires coverage verification. Reject unsupported claims or contradictions in human review even when keyword checks pass. Secondary measures are tool choice, model requests, input, cached input and output tokens. Report missing usage as unknown. A single run per case is exploratory. The two delivery prompts test one policy change, so these are not three independent business problems.
