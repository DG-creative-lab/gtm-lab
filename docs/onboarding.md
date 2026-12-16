# Add a campaign

Choose **New project → New client brief**. Name the project and describe the decision you want to make. Open **Brand, product and reference documents** to add market details, a source claim or approved policy text. Open **Shopper questions and wording test** to define the shoppers, prompts and the copy you want to test. You can start with just a project name. The agent will flag missing evidence.

## Example import

Save this as a JSON file and choose **New project → Import campaign JSON**. The project name is entered separately. This example is synthetic.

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

See the [data contract](../agent_workspace/campaigns/brief.py) and the [complete example](../data/examples/grind.json). The brief needs a brand, at least one shopper and a matching default shopper ID. Optional fields include the following.

- Each profile can have aliases and an expected decision of `Fits`, `No fit`, `Ask` or `Unclear`. The expected decision is the evaluation target.
- Each plan entry identifies a shopper, platform and repetition number. Create one entry per observation.
- Supply both copy variants together. Use `supports` and `excludes` to annotate shopper IDs for each variant and optional additional evidence.
- Offers reference source IDs and shopper IDs. Set a currency code and express amounts in minor units.

## Data and access

The shared skills and tools are installed with the application. The project stores a validated snapshot of the campaign in local SQLite. The optional [workspace configuration](../data/workspace.json) supplies the initial demo project and legacy database mapping. A fresh install without it starts with a neutral project.

Reference text is stored locally in plain text. Use approved excerpts only, up to eight documents and 12,000 characters total. Live analyst mode sends the campaign context, including these documents, to the selected provider. Offline mode runs locally. Imported text is treated as reference material and may still influence model output. Review any generated claims.

This prototype has one local owner. A project separates research within that workspace. A hosted version must authenticate the user and check membership for every operation. A brief cannot grant access, supply a tenant ID or install tools.
