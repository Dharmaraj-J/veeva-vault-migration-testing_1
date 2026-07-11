# Architecture — Veeva → Vault Migration Testing Agent

## Problem

In the life sciences domain, CRM data migrations (Veeva CRM → Vault CRM) require exhaustive reconciliation
between the source and target systems before the migration can be signed off. Today this is done manually:
export CSVs from each system, eyeball or spreadsheet-diff them, and manually log Jira bugs for anything that
looks wrong. It is slow, error-prone, and does not scale as the number of objects and records grows.

## What this project does

This project automates that reconciliation using a **Neuro SAN** multi-agent network. A single natural-language
request ("run the migration validation") triggers an end-to-end pipeline that fetches both datasets, runs five
distinct classes of data-quality checks against a declarative field-mapping sheet, classifies the resulting
issues by severity, and files (or mock-files) a Jira bug per issue group.

## Why an agentic system (not a single script)

- **Separation of concerns** — each stage (fetch source, fetch target, compare, triage, file bugs) is an
  independently testable, independently swappable unit. Swapping the mock CSV fetch for a live Salesforce Bulk
  API call, for example, only touches `SourceFetchTool`.
- **Declarative orchestration** — the pipeline order and the natural-language framing of "what counts as done"
  live in a `.hocon` file, not buried in imperative script logic. A non-engineer (e.g. a QA lead) can read
  `registries/migration_testing.hocon` and understand the workflow.
- **LLM-in-the-loop where it adds value** — the `Orchestrator` uses the LLM to interpret varied phrasings of the
  request ("check referential integrity only", "don't file bugs yet", "just show me record counts") and decide
  which of the five deterministic tools to invoke, without a human needing to write a new script for every
  variant of the ask. The actual comparison logic, meanwhile, is deterministic Python (`CodedTool`s) — the LLM
  orchestrates, but numbers are never "eyeballed" by a model.
- **Extensibility** — adding a sixth test type, or a sixth object to reconcile, means adding rows to
  `mapping_sheet.csv` and (if it's a genuinely new kind of check) one more `CodedTool` node in the network —
  the frontman's instructions already describe how to sequence new tools.

## Agent network

```
                         ┌───────────────┐
        user query  ───▶ │ Orchestrator  │  (frontman, LLM-driven)
                         └───────┬───────┘
                                 │ delegates, in order
        ┌────────────┬──────────┼───────────┬──────────────┐
        ▼            ▼          ▼           ▼              ▼
 SourceFetchTool TargetFetchTool ComparisonTool ValidationTriageTool JiraBugFilerTool
   (CodedTool)     (CodedTool)    (CodedTool)      (CodedTool)         (CodedTool)
```

- **Orchestrator** — the only LLM-instructed agent with real "judgment": interprets the user's request, calls
  the five downstream tools in the correct order, and summarizes the outcome in plain language.
- **SourceFetchTool** — simulates pulling an extract from Veeva CRM (Salesforce). Reads
  `data/source_veeva_account.csv` and `data/source_veeva_call.csv`; in production this would call the
  Salesforce/Veeva Bulk API. Writes results to `sly_data['source_data']`.
- **TargetFetchTool** — the same, for Vault CRM (`data/target_vault_*.csv` → `sly_data['target_data']`).
- **ComparisonTool** — the core validation engine. Loads `data/mapping_sheet.csv` (which declares, per field:
  source/target names, expected data type, whether it's mandatory, whether it's the record key, and whether it
  references another object) and runs all five test types described above, producing a flat list of
  discrepancies in `sly_data['discrepancies']` and `outputs/comparison_report.json`.
- **ValidationTriageTool** — groups discrepancies by record, assigns a severity (Critical / High / Medium /
  Low) per group based on test type, and produces `sly_data['triaged_bugs']` /
  `outputs/triage_report.json`.
- **JiraBugFilerTool** — files one Jira bug per triaged group. Runs against the real Jira REST API if
  `JIRA_BASE_URL` / `JIRA_EMAIL` / `JIRA_API_TOKEN` are set; otherwise runs in **mock mode**, generating
  deterministic ticket IDs and `outputs/bug_report.md` so the pipeline is fully demoable without Jira access.

## Data contract: the mapping sheet

`data/mapping_sheet.csv` is the single source of truth connecting source and target schemas:

| column | meaning |
|---|---|
| `source_object` / `source_field` | Veeva CRM object/field name |
| `target_object` / `target_field` | Vault CRM object/field name |
| `data_type` | expected type (`string`, `integer`, `float`, `date`) |
| `is_mandatory` | whether the target field must be populated |
| `is_key` | whether this field is the record's unique identifier |
| `reference_object` | if set, the target field must reference an existing record in that object (referential integrity) |

This means onboarding a new object pair, or a schema change, requires editing a spreadsheet — not code.

## LLM provider

Configured for **Mistral** (`mistral-large-latest`) via `llm_config.model_name` in
`registries/migration_testing.hocon`, matching the hackathon's free-tier LLM option. Because Neuro SAN is
LLM-agnostic, swapping to OpenAI/Anthropic/Ollama is a one-line change.

## Auditability

Every stage writes its output as a JSON (or Markdown) artifact under `outputs/`, independent of the chat
transcript, so a QA reviewer can inspect exactly what was compared and why a bug was filed without re-running
the agents.
