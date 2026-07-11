"""
TargetFetchTool
----------------
Simulates fetching an extract from Vault CRM for the migrated objects
(account, call). In production this would call the Vault CRM REST API;
for the hackathon it reads pre-exported CSV files.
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


class TargetFetchTool(CodedTool):
    """Fetches target (Vault CRM) records for account and call objects."""

    def invoke(self, args: Dict[str, Any], sly_data: Dict[str, Any]) -> str:
        account_path = os.path.join(DATA_DIR, "target_vault_account.csv")
        call_path = os.path.join(DATA_DIR, "target_vault_call.csv")

        target_data = {
            "account": _read_csv(account_path),
            "call": _read_csv(call_path),
        }
        sly_data["target_data"] = target_data

        counts = {k: len(v) for k, v in target_data.items()}
        return (
            f"Fetched target data from Vault CRM. Record counts: {counts}. "
            f"Data cached in sly_data['target_data'] for downstream agents."
        )

    async def async_invoke(self, args: Dict[str, Any], sly_data: Dict[str, Any]) -> str:
        return self.invoke(args, sly_data)
