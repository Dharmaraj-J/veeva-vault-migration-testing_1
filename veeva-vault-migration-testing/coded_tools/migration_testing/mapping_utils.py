"""Shared helpers used by the Comparison and Validation tools."""

import csv
import os
import re
from datetime import datetime
from typing import Any, Dict, List

DATA_DIR = os.environ.get(
    "MIGRATION_DATA_DIR",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data"),
)

# Business validation rules used by the "data validation" check.
# Keyed by target_field name.
VALIDATION_RULES = {
    "npi_number": {
        "regex": r"^\d{10}$",
        "message": "NPI number must be exactly 10 digits",
    },
    "status": {
        "allowed_values": ["Active", "Inactive"],
        "message": "Status must be one of: Active, Inactive",
    },
    "duration_minutes": {
        "min_value": 1,
        "message": "Duration must be a positive number of minutes",
    },
}


def load_mapping(mapping_path: str = None) -> List[Dict[str, str]]:
    path = mapping_path or os.path.join(DATA_DIR, "mapping_sheet.csv")
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        row["is_mandatory"] = str(row.get("is_mandatory", "")).strip().upper() == "TRUE"
        row["is_key"] = str(row.get("is_key", "")).strip().upper() == "TRUE"
    return rows


def mapping_by_object(mapping_rows: List[Dict[str, str]]) -> Dict[str, List[Dict[str, str]]]:
    """Group mapping rows by target_object (e.g. 'account', 'call')."""
    grouped: Dict[str, List[Dict[str, str]]] = {}
    for row in mapping_rows:
        grouped.setdefault(row["target_object"], []).append(row)
    return grouped


def key_fields(rows: List[Dict[str, str]]):
    """Return (source_key_field, target_key_field) for a group of mapping rows."""
    for row in rows:
        if row["is_key"]:
            return row["source_field"], row["target_field"]
    raise ValueError("No key field defined in mapping for this object")


def check_type(value: str, data_type: str) -> bool:
    """Return True if value is a syntactically valid instance of data_type."""
    if value is None or value == "":
        # Emptiness is handled separately by the mandatory-field check.
        return True
    if data_type == "integer":
        return bool(re.fullmatch(r"-?\d+", value.strip()))
    if data_type == "float":
        try:
            float(value)
            return True
        except ValueError:
            return False
    if data_type == "date":
        try:
            datetime.strptime(value.strip(), "%Y-%m-%d")
            return True
        except ValueError:
            return False
    # "string" and any other type: no structural constraint beyond being text.
    return True


def check_business_rule(field: str, value: str):
    """Return None if OK, otherwise a violation message string."""
    rule = VALIDATION_RULES.get(field)
    if not rule or value is None or value == "":
        return None
    if "regex" in rule and not re.fullmatch(rule["regex"], value.strip()):
        return rule["message"]
    if "allowed_values" in rule and value.strip() not in rule["allowed_values"]:
        return rule["message"]
    if "min_value" in rule:
        try:
            if float(value) < rule["min_value"]:
                return rule["message"]
        except ValueError:
            return rule["message"]
    return None


def index_by_key(records: List[Dict[str, str]], key_field: str) -> Dict[str, Dict[str, str]]:
    return {rec[key_field]: rec for rec in records if rec.get(key_field)}
