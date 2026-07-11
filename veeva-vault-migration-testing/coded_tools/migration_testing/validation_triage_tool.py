"""
ValidationTriageTool
---------------------
Takes the raw discrepancy list produced by ComparisonTool and classifies
each one into a severity level, groups related discrepancies on the same
record together, and produces a clean list of "bug candidates" ready to be
filed in Jira.
"""

import json
import os
from typing import Any, Dict, List

from neuro_san.interfaces.coded_tool import CodedTool

OUTPUT_DIR = os.environ.get(
    "MIGRATION_OUTPUT_DIR",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outputs"),
)

# Severity policy: referential integrity and missing records break downstream
# processes, so they rank highest. Cosmetic field mismatches rank lowest.
SEVERITY_MAP = {
    "record_count": "Critical",
    "referential_integrity": "Critical",
    "mandatory_field": "High",
    "data_type": "High",
    "data_validation": "Medium",
    "field_comparison": "Low",
}


class ValidationTriageTool(CodedTool):
    """Classifies and groups discrepancies into filable bug candidates."""

    def invoke(self, args: Dict[str, Any], sly_data: Dict[str, Any]) -> str:
        discrepancies: List[Dict[str, Any]] = sly_data.get("discrepancies", [])
        if not discrepancies:
            sly_data["triaged_bugs"] = []
            return "No discrepancies were found -- migration data passed all checks. No bugs to triage."

        # Group by (object, record_id) so one Jira bug can cover several
        # related field-level issues on the same record.
        groups: Dict[Any, List[Dict[str, Any]]] = {}
        for d in discrepancies:
            key = (d["object"], d["record_id"])
            groups.setdefault(key, []).append(d)

        triaged = []
        for (obj, rid), items in groups.items():
            severities = [SEVERITY_MAP.get(i["test_type"], "Medium") for i in items]
            order = ["Critical", "High", "Medium", "Low"]
            top_severity = min(severities, key=lambda s: order.index(s))

            summary = f"[Migration] {obj or 'dataset'}" + (f" record '{rid}'" if rid else "") + \
                      f" - {len(items)} issue(s) found"
            description_lines = [f"- ({i['test_type']}) {i['description']}" for i in items]

            triaged.append(
                {
                    "object": obj,
                    "record_id": rid,
                    "severity": top_severity,
                    "test_types": sorted({i["test_type"] for i in items}),
                    "issue_count": len(items),
                    "summary": summary,
                    "description": "\n".join(description_lines),
                    "raw_issues": items,
                }
            )

        severity_order = ["Critical", "High", "Medium", "Low"]
        triaged.sort(key=lambda b: severity_order.index(b["severity"]))

        sly_data["triaged_bugs"] = triaged

        os.makedirs(OUTPUT_DIR, exist_ok=True)
        report_path = os.path.join(OUTPUT_DIR, "triage_report.json")
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(triaged, f, indent=2)

        counts = {}
        for b in triaged:
            counts[b["severity"]] = counts.get(b["severity"], 0) + 1

        return (
            f"Triaged {len(discrepancies)} raw discrepancies into {len(triaged)} bug candidate(s). "
            f"Severity breakdown: {counts}. Full report written to {report_path}."
        )

    async def async_invoke(self, args: Dict[str, Any], sly_data: Dict[str, Any]) -> str:
        return self.invoke(args, sly_data)
