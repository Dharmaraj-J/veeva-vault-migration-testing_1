"""
ComparisonTool
--------------
Runs the five migration test types against the source (Veeva) and target
(Vault) records that were previously fetched into sly_data by
SourceFetchTool / TargetFetchTool:

  1. Record count check
  2. Field comparison with data type check
  3. Referential integrity check
  4. Data validation (business format rules)
  5. Mandatory field check

Results are written to sly_data['discrepancies'] (a flat list) and to
outputs/comparison_report.json for auditability.
"""

import json
import os
from typing import Any, Dict, List

from neuro_san.interfaces.coded_tool import CodedTool

try:
    # Works when AGENT_TOOL_PATH scopes coded_tools/migration_testing/ directly
    # onto sys.path (the standard neuro-san-studio convention for tools that
    # live in a folder matching the .hocon file name).
    from mapping_utils import (
        load_mapping,
        mapping_by_object,
        key_fields,
        check_type,
        check_business_rule,
        index_by_key,
    )
except ImportError:
    # Fallback if the tool is instead imported as a package.
    from coded_tools.migration_testing.mapping_utils import (
        load_mapping,
        mapping_by_object,
        key_fields,
        check_type,
        check_business_rule,
        index_by_key,
    )

OUTPUT_DIR = os.environ.get(
    "MIGRATION_OUTPUT_DIR",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "outputs"),
)


def _add(discrepancies: List[Dict[str, Any]], test_type, obj, record_id, field, source_value, target_value, description):
    discrepancies.append(
        {
            "test_type": test_type,
            "object": obj,
            "record_id": record_id,
            "field": field,
            "source_value": source_value,
            "target_value": target_value,
            "description": description,
        }
    )


class ComparisonTool(CodedTool):
    """Compares source and target datasets across all five test types."""

    def invoke(self, args: Dict[str, Any], sly_data: Dict[str, Any]) -> str:
        source_data = sly_data.get("source_data")
        target_data = sly_data.get("target_data")
        if not source_data or not target_data:
            return (
                "ERROR: source_data / target_data not found in sly_data. "
                "Run SourceFetchTool and TargetFetchTool first."
            )

        mapping_rows = load_mapping()
        grouped = mapping_by_object(mapping_rows)

        discrepancies: List[Dict[str, Any]] = []

        for obj, rows in grouped.items():
            src_key_field, tgt_key_field = key_fields(rows)
            src_records = index_by_key(source_data.get(obj, []), src_key_field)
            tgt_records = index_by_key(target_data.get(obj, []), tgt_key_field)

            # 1. Record count check
            if len(src_records) != len(tgt_records):
                _add(
                    discrepancies, "record_count", obj, None, None,
                    len(src_records), len(tgt_records),
                    f"Source has {len(src_records)} '{obj}' records but target has {len(tgt_records)}.",
                )
            missing_in_target = set(src_records) - set(tgt_records)
            extra_in_target = set(tgt_records) - set(src_records)
            for rid in missing_in_target:
                _add(discrepancies, "record_count", obj, rid, tgt_key_field, "present", "MISSING",
                     f"Record '{rid}' exists in source but is missing in target.")
            for rid in extra_in_target:
                _add(discrepancies, "record_count", obj, rid, tgt_key_field, "MISSING", "present",
                     f"Record '{rid}' exists in target but was not present in source.")

            # For records present in both: field comparison, data type, mandatory, data validation
            for rid in sorted(set(src_records) & set(tgt_records)):
                src_rec = src_records[rid]
                tgt_rec = tgt_records[rid]

                for row in rows:
                    sfield, tfield = row["source_field"], row["target_field"]
                    dtype = row["data_type"]
                    src_val = (src_rec.get(sfield) or "").strip()
                    tgt_val = (tgt_rec.get(tfield) or "").strip()

                    # 5. Mandatory field check
                    if row["is_mandatory"] and tgt_val == "":
                        _add(discrepancies, "mandatory_field", obj, rid, tfield, src_val, tgt_val,
                             f"Mandatory field '{tfield}' is empty in target for record '{rid}'.")
                        continue  # skip further checks on an empty mandatory field

                    # 2b. Data type check
                    if not check_type(tgt_val, dtype):
                        _add(discrepancies, "data_type", obj, rid, tfield, src_val, tgt_val,
                             f"Field '{tfield}' expected type '{dtype}' but value '{tgt_val}' does not conform.")
                        continue  # a malformed value isn't meaningfully "comparable" further

                    # 4. Data validation (business format rules)
                    violation = check_business_rule(tfield, tgt_val)
                    if violation:
                        _add(discrepancies, "data_validation", obj, rid, tfield, src_val, tgt_val, violation)

                    # 2a. Field comparison (skip the key field itself, already matched)
                    if tfield != tgt_key_field and src_val != tgt_val:
                        _add(discrepancies, "field_comparison", obj, rid, tfield, src_val, tgt_val,
                             f"Value mismatch on '{tfield}' for record '{rid}': "
                             f"source='{src_val}' vs target='{tgt_val}'.")

                # 3. Referential integrity check
                for row in rows:
                    ref_obj = row.get("reference_object")
                    if not ref_obj:
                        continue
                    tfield = row["target_field"]
                    tgt_val = (tgt_rec.get(tfield) or "").strip()
                    if not tgt_val:
                        continue
                    ref_group = grouped.get(ref_obj, [])
                    if not ref_group:
                        continue
                    _, ref_key_field = key_fields(ref_group)
                    ref_keys = set(index_by_key(target_data.get(ref_obj, []), ref_key_field))
                    if tgt_val not in ref_keys:
                        _add(discrepancies, "referential_integrity", obj, rid, tfield, None, tgt_val,
                             f"Field '{tfield}'='{tgt_val}' on record '{rid}' does not match any "
                             f"'{ref_key_field}' in target object '{ref_obj}'.")

        sly_data["discrepancies"] = discrepancies

        os.makedirs(OUTPUT_DIR, exist_ok=True)
        report_path = os.path.join(OUTPUT_DIR, "comparison_report.json")
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(discrepancies, f, indent=2)

        by_type = {}
        for d in discrepancies:
            by_type[d["test_type"]] = by_type.get(d["test_type"], 0) + 1

        return (
            f"Comparison complete. Found {len(discrepancies)} discrepancies across "
            f"{len(grouped)} object(s). Breakdown by test type: {by_type}. "
            f"Full report written to {report_path}."
        )

    async def async_invoke(self, args: Dict[str, Any], sly_data: Dict[str, Any]) -> str:
        return self.invoke(args, sly_data)
