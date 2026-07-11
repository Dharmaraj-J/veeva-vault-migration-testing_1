"""
SourceFetchTool
----------------
Simulates fetching an extract from Veeva CRM (Salesforce-based) for the
objects covered by the migration (Account, Call2). In a production
deployment this would call the Salesforce/Veeva REST or Bulk API; for the
hackathon it reads pre-exported CSV files so the whole pipeline can run
end-to-end without live credentials.

The loaded records are placed into sly_data so downstream agents
(Comparison, Validation/Triage, Jira Bug Filer) can access them without
re-reading files from disk.
"""

import csv
import os
from typing import Any, Dict

from neuro_san.interfaces.coded_tool import CodedTool

DATA_DIR = os.environ.get(
    "MIGRATION_DATA_DIR",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data"),
)


def _read_csv(path: str):
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class SourceFetchTool(CodedTool):
    """Fetches source (Veeva CRM) records for Account and Call2 objects."""

    def invoke(self, args: Dict[str, Any], sly_data: Dict[str, Any]) -> str:
        account_path = os.path.join(DATA_DIR, "source_veeva_account.csv")
        call_path = os.path.join(DATA_DIR, "source_veeva_call.csv")

        source_data = {
            "account": _read_csv(account_path),
            "call": _read_csv(call_path),
        }
        sly_data["source_data"] = source_data

        counts = {k: len(v) for k, v in source_data.items()}
        return (
            f"Fetched source data from Veeva CRM. Record counts: {counts}. "
            f"Data cached in sly_data['source_data'] for downstream agents."
        )

    async def async_invoke(self, args: Dict[str, Any], sly_data: Dict[str, Any]) -> str:
        return self.invoke(args, sly_data)
