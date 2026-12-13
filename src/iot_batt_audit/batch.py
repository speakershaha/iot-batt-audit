"""Strict UTF-8 CSV adapter for the pair audit. No evidence is inferred from blanks."""
from collections import Counter
from decimal import Decimal, InvalidOperation
import csv
from pathlib import Path
import re

from .pairs import (CHECKLIST, COUNTS, OBSERVED, PREDICTED, UNKNOWN,
                    audit_pair, checklist_fields)
from .profile import number

SIDES = {"prediction": PREDICTED, "observation": OBSERVED}
COLUMNS = {
    f"{side}.{key}"
    for side, categories in SIDES.items()
    for code in categories
    for key in checklist_fields(code, side == "prediction")
}
COLUMNS.update(f"{side}.days" for side in SIDES)
ALLOWED = COLUMNS | {"name", "doi", "note"} | {f"conflict.{code}" for code in CHECKLIST}
FIELD_CODE = {key: code for code, (_, names) in CHECKLIST.items() for key in names}


def _convert(field, value):
    if field in COUNTS:
        if not re.fullmatch(r"[0-9]+", value):
            raise ValueError("expected an unsigned integer")
        return int(value)
    if field == "independent_test":
        if value.lower() not in {"true", "false"}:
            raise ValueError("expected true or false")
        return value.lower() == "true"
    if field in {"years", "days", "temperature_c", "eol_v"}:
        if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?", value):
            raise ValueError("expected a decimal number")
        parsed = float(value)
        if parsed == 0 and not Decimal(value).is_zero():
            raise ValueError("number underflows")
        if field == "days":
            return number(parsed, "days") / 365.25
        return parsed
    return value


def _audit_row(row):
    pair = {"name": row["name"], "prediction": {}, "observation": {}}
    conflicts = {}
    for column, value in row.items():
        if not value or "." not in column:
            continue
        side, field = column.split(".")
        if side == "conflict":
            conflicts[field] = value
            continue
        if value.lower() in UNKNOWN and field != "status":
            continue
        try:
            converted = _convert(field, value)
        except (ValueError, InvalidOperation) as exc:
            raise ValueError(f"{column}: {exc}") from exc
        if field == "days":
            field = "years"
        if field in pair[side]:
            raise ValueError(f"supply either {side}.days or {side}.years")
        pair[side][field] = converted
    result = audit_pair(pair, conflicts=conflicts)
    for key in ("doi", "note"):
        if row.get(key):
            result[key] = row[key]
    return result


def _category(reason):
    code = reason.split("_")[0]
    if code in CHECKLIST:
        return code
    if reason.endswith("_mismatch"):
        return FIELD_CODE[reason.removesuffix("_mismatch")]
    if reason.endswith(("_branch_only", "_not_battery_input")):
        return "C1"
    if reason in {"independence_unconfirmed", "shared_input_and_test"}:
        return "C9"
    return "C5"  # duration, censoring, threshold and end event


def _summarize(records):
    comparable = sum(row["comparable"] for row in records)
    reasons = Counter(reason for row in records for reason in row["blockers"])
    coverage = {code: {"R": 0, "P": 0, "NR": 0} for code in CHECKLIST}
    for record in records:
        for check in record["checklist"]:
            coverage[check["id"]][check["coverage"]] += 1
    return {
        "name": "Batch summary",
        "summary": {"total": len(records), "comparable": comparable,
                    "blocked": len(records) - comparable,
                    "right_censored": sum(row["observed_is_lower_bound"] for row in records)},
        "coverage": coverage,
        "conflicts": [{"category": _category(reason), "reason": reason, "rows": count}
                      for reason, count in sorted(reasons.items(), key=lambda x: (_category(x[0]), x[0]))],
        "records": records,
    }


def audit_batch(path):
    """Audit a CSV file. Reject malformed rows before emitting any report."""
    records, names = [], set()
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        try:
            header = [key.strip() for key in next(reader, [])]
            if len(set(header)) != len(header):
                raise ValueError("duplicate CSV columns")
            if "name" not in header or not COLUMNS.intersection(header):
                raise ValueError("CSV needs name and at least one prediction or observation field")
            unknown = set(header) - ALLOWED
            if unknown:
                raise ValueError(f"unknown CSV columns: {sorted(unknown)}")
            for values in reader:
                if not values:
                    continue
                if len(values) != len(header):
                    raise ValueError(f"expected {len(header)} columns, got {len(values)}")
                row = dict(zip(header, (value.strip() for value in values)))
                if row["name"] in names:
                    raise ValueError(f"duplicate name: {row['name']!r}")
                names.add(row["name"])
                records.append(_audit_row(row))
        except (csv.Error, ValueError) as exc:
            raise ValueError(f"CSV line {reader.line_num}: {exc}") from exc
    if not records:
        raise ValueError("CSV contains no data rows")
    return _summarize(records)
