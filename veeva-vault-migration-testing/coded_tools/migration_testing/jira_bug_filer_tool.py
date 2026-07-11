"""
JiraBugFilerTool
-----------------
Files a Jira bug for each triaged discrepancy group.

If JIRA_BASE_URL, JIRA_EMAIL and JIRA_API_TOKEN are set in the environment,
this tool creates real issues via the Jira REST API. Otherwise (the
default for the hackathon, since real Jira credentials are usually not
available) it runs in MOCK mode: it generates deterministic fake ticket
IDs and writes a human-readable bug report so the demo still shows the
full pipeline end-to-end.
"""

import json
import os
from typing import Any, Dict, List

import requests
from neuro_san.interfaces.coded_tool import CodedTool

OUTPUT_DIR = os.environ.get(
    "MIGRATION_OUTPUT_DIR",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outputs"),
)


class JiraBugFilerTool(CodedTool):
    """Files (or mocks) Jira bugs for each triaged discrepancy group."""

    def invoke(self, args: Dict[str, Any], sly_data: Dict[str, Any]) -> str:
        triaged_bugs: List[Dict[str, Any]] = sly_data.get("triaged_bugs", [])
        if not triaged_bugs:
            return "No bug candidates to file. Migration data passed all checks."

        base_url = os.environ.get("JIRA_BASE_URL")
        email = os.environ.get("JIRA_EMAIL")
        api_token = os.environ.get("JIRA_API_TOKEN")
        project_key = os.environ.get("JIRA_PROJECT_KEY", "MIG")

        live_mode = bool(base_url and email and api_token)
        filed = []

        if live_mode:
            auth = (email, api_token)
            headers = {"Content-Type": "application/json"}
            for bug in triaged_bugs:
                payload = {
                    "fields": {
                        "project": {"key": project_key},
                        "summary": bug["summary"],
                        "description": bug["description"],
                        "issuetype": {"name": "Bug"},
                        "priority": {"name": bug["severity"]},
                    }
                }
                try:
                    resp = requests.post(
                        f"{base_url}/rest/api/2/issue",
                        json=payload,
                        auth=auth,
                        headers=headers,
                        timeout=30,
                    )
                    resp.raise_for_status()
                    key = resp.json().get("key")
                    filed.append({**bug, "jira_key": key, "mode": "live"})
                except Exception as exc:  # noqa: BLE001 - surface any API error into the report
                    filed.append({**bug, "jira_key": None, "mode": "live_error", "error": str(exc)})
        else:
            for idx, bug in enumerate(triaged_bugs, start=1):
                mock_key = f"{project_key}-{1000 + idx}"
                filed.append({**bug, "jira_key": mock_key, "mode": "mock"})

        sly_data["filed_bugs"] = filed

        os.makedirs(OUTPUT_DIR, exist_ok=True)
        json_path = os.path.join(OUTPUT_DIR, "jira_bugs.json")
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(filed, f, indent=2)

        md_path = os.path.join(OUTPUT_DIR, "bug_report.md")
        with open(md_path, "w", encoding="utf-8") as f:
            f.write("# Veeva -> Vault Migration Testing - Bug Report\n\n")
            f.write(f"Mode: {'LIVE Jira' if live_mode else 'MOCK (no Jira credentials configured)'}\n\n")
            f.write(f"Total bugs filed: {len(filed)}\n\n")
            for b in filed:
                f.write(f"## {b.get('jira_key')} - {b['summary']} (Severity: {b['severity']})\n\n")
                f.write(f"{b['description']}\n\n---\n\n")

        mode_note = "against a live Jira project" if live_mode else \
            "in MOCK mode (set JIRA_BASE_URL / JIRA_EMAIL / JIRA_API_TOKEN to file real bugs)"
        return (
            f"Filed {len(filed)} Jira bug(s) {mode_note}. "
            f"Details written to {json_path} and {md_path}."
        )

    async def async_invoke(self, args: Dict[str, Any], sly_data: Dict[str, Any]) -> str:
        return self.invoke(args, sly_data)
