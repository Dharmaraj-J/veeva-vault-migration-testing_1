# Project Summary — Veeva → Vault Migration Testing Agent

## The problem

Life-sciences organizations running a CRM migration from Veeva CRM to Vault CRM need to prove, record by
record and field by field, that the migration was faithful before they can cut over. Today that reconciliation
is manual: someone exports CSVs from both systems, compares them (often in Excel), and files bugs one at a
time in Jira. For anything beyond a handful of objects this is slow, inconsistent between reviewers, and easy
to get wrong — a single missed referential-integrity break can mean broken records in production.

## The idea

Automate the entire reconciliation workflow as a multi-agent system built on **Neuro SAN** (Cognizant AI Lab's
open-source agent orchestration framework). Instead of running a fixed script, a QA engineer sends a single
natural-language request — "run the migration validation" — to a frontman `Orchestrator` agent, which
delegates to five specialized tool-agents that fetch the source and target extracts, run five distinct classes
of validation, triage the findings by severity, and file Jira bugs automatically.

## What it covers

The five test types requested for this migration are all implemented as deterministic logic (not
LLM guesswork), driven by a declarative field-mapping sheet:

1. **Record count check** — did every record survive the migration (nothing dropped or duplicated)?
2. **Field comparison with data type check** — do values match, and are they still the right shape (dates
   look like dates, numbers look like numbers)?
3. **Referential integrity check** — do foreign keys (e.g., a Call's Account reference) still point at a
   record that actually exists in the target?
4. **Data validation** — do values obey domain rules that go beyond basic typing (NPI numbers are 10 digits,
   Status is one of a fixed set of values, durations are positive)?
5. **Mandatory field check** — is every field the business considers required actually populated in the
   target?

## How the agentic system achieves it

- An `Orchestrator` agent (LLM-driven, via Mistral) interprets the request and calls five `CodedTool`
  agents in a fixed, auditable order: `SourceFetchTool` → `TargetFetchTool` → `ComparisonTool` →
  `ValidationTriageTool` → `JiraBugFilerTool`.
- Data is passed between agents through Neuro SAN's `sly_data` channel and is also persisted to `outputs/`
  as JSON/Markdown at each stage, so results can be audited outside the chat transcript.
- The mapping between Veeva and Vault schemas — field names, expected types, mandatory/key/reference flags —
  lives entirely in `data/mapping_sheet.csv`. Onboarding a new object or field is a spreadsheet edit, not a
  code change.
- `JiraBugFilerTool` files real bugs when Jira credentials are configured, and otherwise runs in a
  deterministic **mock mode** so the whole pipeline (including a full bug report) is demoable without needing
  organizer-provided Jira access.
- Sample source/target CSVs are seeded with six representative issues — a missing record, a broken account
  reference, a malformed NPI number, a blank mandatory status field, a non-numeric call duration, and a
  provider name mismatch — so the network has real discrepancies to find, triage, and report on a first run.

## Why this matters

This turns a multi-hour, error-prone manual reconciliation into a single conversational request that finishes
in seconds and produces an auditable, severity-ranked bug list ready for a QA lead to review. Because the
comparison logic is deterministic Python wrapped as Neuro SAN `CodedTool`s (the LLM only orchestrates, it never
"eyeballs" the numbers), the results are reproducible and trustworthy — a property that matters a great deal
when the downstream consequence of a missed bug is a broken production CRM record for a real physician
account.

## What's next

- Swap the CSV-based fetch tools for live Salesforce Bulk API (Veeva) and Vault CRM REST API calls.
- Add more objects (e.g., Product, Sample, HCP Consent) purely by extending `mapping_sheet.csv`.
- Add a summarization/reporting agent that turns `outputs/triage_report.json` into a stakeholder-ready
  migration sign-off memo.
