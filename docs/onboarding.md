# Add a campaign

## Start with a question or brief

For a repeat client, save a [brand and product](workspace-knowledge.md) under **Projects → Knowledge base**. Choose the saved product at project creation to pin its policy and catalogue version. A brief alone works for a one-off campaign. Only linked projects can access that client’s [approved procedures](workspace-procedures.md).

Optional **Client notes** support labels such as `Product: Trail tent` and `Market: Norway`. Ask “Check the research scope against my client notes” to see which claims conflict with the brief.

1. Choose **New project**. Paste a question, upload UTF-8 Markdown or plain text (12,000 characters), or use [the Grind example](../data/examples/grind-discovery.md). Keep private shopper information and credentials out of the project. An optional live model turn later includes the brief and reference material.
2. Choose **Review scope**. Local rules suggest values for labelled lines like `Product: Decaf pods` and `Market: UK`. For loose requests, check the suggested goal and brand. The form asks for missing details. Confirm the audience and shopping behaviour separately. Leave demographics unspecified if irrelevant.
3. Choose one or more platforms. ChatGPT Search, Meta Muse and Google AI Mode can have one manual pilot slot each if you supply an unbranded question. ChatGPT Dots needs a disclosed, consented case. Google AI Overviews needs its own search sample. For the UK Grind decaf study these two appear as separate generated tasks outside the planned consumer count.
4. Choose **Preview plan** and edit any assumption before **Approve & create project**. The original request stays with the project. Confirmed fields guide analysis. Use **Brief** to revisit the plan or ask for it in chat.
5. Verify the product and record dated sources before judging fit. A shopper with unclear fit cannot receive a verified endorsement label. Use an export and a new project to add sources, set confirmed fit, introduce unsuitable controls and schedule matched repeats before formal scoring. The single pilot question tests the workflow.

### Find the questions

Open **AI platforms** in the project brief after approval. The platform list distinguishes sources already in scope from those available in a new study. Selecting a platform during planning sets the question queue. It does not sign in, fetch responses or grant permission to run searches.

Use **Planned questions** for approved observations and **Exploratory questions** for separate UK Grind trials. **Ask about** a platform opens a read-only review across all its shoppers. Opening [the bundled demo](http://127.0.0.1:8774/?platforms=1) shows ChatGPT Search and Google AI Mode in scope. Changing the mix creates another project so earlier evidence remains comparable.

## Advanced setup

Choose **New project → Advanced setup / JSON → New client brief**. Name the project and describe the decision you want to make. Open **Brand, product and reference documents** to add market details, a source claim or approved policy text. Open **Shopper questions and wording test** to define the shoppers, prompts and the copy you want to test. You can start with just a project name. The agent will flag missing evidence.

## Example import

Save this as a JSON file and choose **New project → Advanced setup / JSON → Import campaign JSON**. The project name is entered separately. This example is synthetic.

```json
{
  "brief": {"brand": "Studio", "item": "Headphones", "goal": "Clarify wired compatibility"},
  "documents": [{"title": "Product policy", "text": "Only claim compatibility with a 3.5 mm jack."}],
  "profiles": {"wired": {"label": "Wired listener", "expected": "Fits"}},
  "default_case": "wired",
  "plan": {
    "sample-1": {"case": "wired", "surface": "ChatGPT", "prompt": "Which headphones work with a 3.5 mm jack?", "repeat": 1}
  },
  "current": {"text": "Over-ear headphones"},
  "proposed": {"text": "Over-ear headphones with a 3.5 mm plug", "supports": ["wired"]}
}
```

Ask the agent to compare the current and proposed wording. The initial result is **Unclear** because the current copy has no annotation. The proposed wording scores **Fits** because the operator marked it as supporting the wired shopper. This exercise checks an assumption. Only reviewed answers from the selected consumer platform contribute to observed recommendations.

## Revise a study

Use **Brief → Export campaign JSON**. Edit the exported file and import it into a new project to keep the previous study reproducible. The export includes reference documents. Chats and reviewed observations stay with the original project.

See the [data contract](../gtm_lab/campaigns/brief.py) and the [complete example](../data/examples/grind.json). The brief needs a brand, at least one shopper and a matching default shopper ID. Optional fields include the following.

- Each profile can have aliases and an expected decision of `Fits`, `No fit`, `Ask` or `Unclear`. The expected decision is the evaluation target.
- Each plan entry identifies a shopper, platform and repetition number. Create one entry per observation.
- Supply both copy variants together. Use `supports` and `excludes` to annotate shopper IDs for each variant and optional additional evidence.
- Offers reference source IDs and shopper IDs. Set a currency code and express amounts in minor units.

## Data and access

The shared skills and tools are installed with the application. The workspace stores a validated campaign snapshot in SQLite locally or PostgreSQL for a returning reviewer. The optional [workspace configuration](../data/workspace.json) supplies the initial demo project and legacy database mapping. A fresh install without it starts with a neutral project.

Reference documents are stored as plain text with the campaign. Use approved excerpts only, up to eight documents and 12,000 characters total. Live analyst mode sends the campaign context, including these documents, to the selected provider. Offline mode runs locally. Imported text is treated as reference material and may still influence model output. Review any generated claims.

Local databases have one owner. A [hosted access code](hosted-workspaces.md) selects one reviewer’s workspace. Projects separate studies within it. A brief cannot grant access, supply a tenant ID or install tools.
