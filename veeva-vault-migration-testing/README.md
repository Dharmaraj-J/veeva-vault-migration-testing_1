# Veeva CRM → Vault CRM Migration Testing Agent

An agentic application built on [Neuro SAN](https://github.com/cognizant-ai-lab/neuro-san-studio) (Cognizant AI Lab)
that automates data-migration testing for a life-sciences CRM migration from **Veeva CRM** (source) to
**Vault CRM** (target). A frontman `Orchestrator` agent delegates to five specialized tool-agents that fetch,
compare, triage, and file bugs for migration discrepancies.

> **Verified working** against the `hackathon` branch of `cognizant-ai-lab/neuro-san-studio` as of July 2026.
> The steps below reflect exact fixes found while debugging a live run — follow them in order.

## What it tests

| # | Test type | What it catches |
|---|---|---|
| 1 | Record count check | Records dropped or duplicated during migration |
| 2 | Field comparison + data type check | Value mismatches and malformed types |
| 3 | Referential integrity check | Foreign-key references broken during migration |
| 4 | Data validation | Business format rules (NPI format, allowed status values, positive durations) |
| 5 | Mandatory field check | Required fields left null/blank in the target |

## Architecture (see `architecture.md` for full detail)

```
User ──▶ Orchestrator (frontman, Mistral)
              │
              ├─▶ SourceFetchTool        (reads Veeva CRM export)
              ├─▶ TargetFetchTool        (reads Vault CRM export)
              ├─▶ ComparisonTool         (runs all 5 test types)
              ├─▶ ValidationTriageTool   (severity classification + grouping)
              └─▶ JiraBugFilerTool       (files bugs, mock mode by default)
```

## Project structure

```
.
├── coded_tools/
│   └── migration_testing/
│       ├── source_fetch_tool.py
│       ├── target_fetch_tool.py
│       ├── comparison_tool.py
│       ├── validation_triage_tool.py
│       ├── jira_bug_filer_tool.py
│       └── mapping_utils.py
├── registries/
│   ├── migration_testing.hocon      # the agent network definition
│   └── manifest.hocon               # registers the network above
├── data/
│   ├── mapping_sheet.csv
│   ├── source_veeva_account.csv
│   ├── source_veeva_call.csv
│   ├── target_vault_account.csv     # contains seeded issues
│   └── target_vault_call.csv
├── outputs/                         # reports are written here at runtime
├── architecture.md
├── summary.md
├── requirements.txt
├── .env.example
└── README.md
```

The sample data intentionally contains six seeded issues (a missing account, a broken account reference, a
malformed NPI number, a blank mandatory status, a non-numeric call duration, and a name mismatch) so the agent
network has real discrepancies to find on the first run.

## Setup (Windows / PowerShell)

```powershell
# 1) Get the neuro-san-studio hackathon branch
cd C:\hackathon
git clone -b hackathon https://github.com/cognizant-ai-lab/neuro-san-studio.git
cd neuro-san-studio

# 2) Create and activate a virtual environment
python -m venv venv
.\venv\Scripts\Activate.ps1
# If PowerShell blocks the script with an execution-policy error, run this once:
#   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
#   then re-run the Activate.ps1 line above

# 3) Install dependencies
pip install -r requirements.txt
pip install -r C:\hackathon\veeva-vault-migration-testing\requirements.txt

# 4) Copy this project's tool + data + registry files into the checkout
Copy-Item -Recurse -Force C:\hackathon\veeva-vault-migration-testing\coded_tools\migration_testing .\coded_tools\
Copy-Item -Force C:\hackathon\veeva-vault-migration-testing\registries\migration_testing.hocon .\registries\
Copy-Item -Recurse -Force C:\hackathon\veeva-vault-migration-testing\data .\
```

> ⚠️ **Do not overwrite `registries\manifest.hocon`** if the hackathon branch already has one with other
> sample networks in it — instead open it and add this line before the closing `}`:
> `"migration_testing.hocon": true,`
> If there is no existing manifest, just copy ours:
> `Copy-Item -Force C:\hackathon\veeva-vault-migration-testing\registries\manifest.hocon .\registries\manifest.hocon`

```powershell
# 5) Configure your Mistral API key
notepad .env
```
Add this line (create the file if it doesn't exist), then save and close:
```
MISTRAL_API_KEY=your_mistral_api_key_here
```
Get a key from admin.mistral.ai.

> Python 3.13 note: if you hit dependency build errors, use Python 3.11/3.12 for the venv instead
> (`py -3.11 -m venv venv`).

## Run

**Important — use absolute paths, not `./`-relative ones.** A leading `./` in `AGENT_TOOL_PATH` breaks Python's
module resolution on Windows (it gets misread as a relative-import package marker). Set both env vars using
`Resolve-Path` so they're absolute, **in the same PowerShell window you'll run the server from**:

```powershell
$env:AGENT_MANIFEST_FILE = (Resolve-Path .\registries\manifest.hocon).Path
$env:AGENT_TOOL_PATH = (Resolve-Path .\coded_tools).Path
python -m neuro_san_studio run
```

(Note: this branch uses a CLI — the command is `python -m neuro_san_studio run`, **not**
`python -m neuro_san_studio.run`.)

This starts the Neuro SAN server and the nsflow web client (check the terminal output for the exact URL/port —
commonly `http://localhost:4173`). In the client, select the **migration_testing** agent network and send:

```
Run the migration validation
```

The `Orchestrator` will fetch source and target data, run all five checks, triage the results, and file mock
Jira bugs. Check `outputs\comparison_report.json`, `outputs\triage_report.json`, and `outputs\bug_report.md`
for the full results.

If you'd rather sanity-check the network from the terminal without the full UI:
```powershell
python -m neuro_san_studio chat
```

## Using your own data

Replace the CSVs in `data\` with real exports (keeping the same column names, or updating
`data\mapping_sheet.csv` to match your schema) and re-run. Only `mapping_sheet.csv` needs to change for a
straightforward field remap — no code changes required.

## Filing real Jira bugs

By default `JiraBugFilerTool` runs in **mock mode** (no network calls). To file real bugs, set
`JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN`, and `JIRA_PROJECT_KEY` in `.env`.

## Troubleshooting (all verified against real errors hit during setup)

- **`python -m neuro_san_studio.run` → "No module named neuro_san_studio.run"** — this branch exposes a CLI,
  not a `run` submodule. Use `python -m neuro_san_studio run` (a space, not a dot) instead.
- **`No llm entry for model_name mistral-large-latest`** — this branch's LLM registry doesn't resolve plain
  Mistral model names automatically. `registries/migration_testing.hocon` in this project already sets the
  correct combination:
  ```hocon
  "llm_config": {
      "class": "langchain_mistralai.chat_models.ChatMistralAI",
      "model_name": "mistral-medium-latest",
  }
  ```
  If you change the model, keep the explicit `class` field.
- **`Could not find class "SourceFetchTool" ... under AGENT_TOOL_PATH "./coded_tools"`** — caused by a leading
  `./` in `AGENT_TOOL_PATH`, which Python's import resolver misreads as a relative-import package marker on
  Windows. Fix: set `AGENT_TOOL_PATH` (and `AGENT_MANIFEST_FILE`) to **absolute paths** via
  `(Resolve-Path ...).Path`, as shown in the Run section above, and restart the server after setting them.
- **Env vars "disappear"** — `$env:` variables only exist in the PowerShell window they were set in. If you
  open a new terminal or the server was started before you set them, they won't apply. Set them in the same
  window immediately before running `python -m neuro_san_studio run`, and restart the server after any change.
- **`venv\Scripts\Activate.ps1` fails / "running scripts is disabled"** — run
  `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in the same window, then retry.
- **The agent reports plausible-looking results but they don't match your data** — check `logs\server.log` for
  a traceback. `registries/migration_testing.hocon`'s Orchestrator instructions explicitly forbid it from
  fabricating results when a tool call fails, but it's worth double-checking `outputs\comparison_report.json`
  against your actual data if anything looks suspicious.
- **Python 3.13 build errors** — use Python 3.11/3.12 for the virtual environment instead.
