import csv
import json
import os
import subprocess
import sys

import pytest

from conftest import EXAMPLES
from iot_batt_audit import audit_batch, audit_pair
from iot_batt_audit.cli import main

DEMO = EXAMPLES / "batch.csv"
PAPERS = EXAMPLES / "literature_cases" / "cases.csv"


def record(pair):
    return {"name": pair["name"], **{side + "." + k: v
            for side in ("prediction", "observation") for k, v in pair[side].items()}}


def make_csv(tmp_path, *records):
    path = tmp_path / "data.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, list(dict.fromkeys(k for r in records for k in r)))
        writer.writeheader()
        writer.writerows(records)
    return path


def invoke(*args):
    env = os.environ.copy()
    env.update(PYTHONUTF8="1", PYTHONPATH=str(EXAMPLES.parent / "src"))
    return subprocess.run([sys.executable, "-B", "-m", "iot_batt_audit", "audit-batch", *args],
                          env=env, capture_output=True, encoding="utf-8", timeout=15)


def test_pair_parity_and_synthetic_sample(pair):
    report = audit_batch(DEMO)
    assert report["summary"] == dict(total=2, comparable=2, blocked=0, right_censored=0)
    assert report["records"][0] == audit_pair(pair)
    assert report["records"][1]["signed_error_pct"] < 0
    assert report["conflicts"] == []
    assert all(c == dict(R=2, P=0, NR=0) for c in report["coverage"].values())


def test_bom_quoted_multiline_and_alternate_units(tmp_path, pair):
    row = record(pair)
    row["name"] = '土壤, "一号"'
    row["note"] = "first\nsecond"
    row["prediction.days"] = 438.3
    del row["prediction.years"]
    row["observation.transactions"] = "0"
    row["prediction.independent_test"] = " TRUE "
    result = audit_batch(make_csv(tmp_path, row))["records"][0]
    assert result["name"] == row["name"] and result["note"] == row["note"]
    assert result["signed_error_pct"] == pytest.approx(20)


def test_mixed_rows_and_overlapping_reasons(tmp_path, pair):
    a = record(pair)
    b = {**a, "name": "B", "observation.status": "right_censored",
         "observation.boundary": "rf_only", "prediction.workload": "other"}
    c = {**a, "name": "C", "prediction.workload": "other", "observation.eol_v": "NR"}
    result = audit_batch(make_csv(tmp_path, a, b, c))
    assert result["summary"] == dict(total=3, comparable=1, blocked=2, right_censored=1)
    assert result["coverage"]["C5"] == dict(R=2, P=1, NR=0)
    assert result["coverage"]["C3"]["R"] == 3
    assert {"category": "C3", "reason": "workload_mismatch", "rows": 2} in result["conflicts"]
    assert result["records"][1]["observed_is_lower_bound"]
    assert all(r["absolute_error_pct"] is None for r in result["records"][1:])


@pytest.mark.parametrize("field,value,category,reason", [
    ("observation.hardware", "rev X", "C1", "hardware_mismatch"),
    ("prediction.boundary", "rf_only", "C1", "prediction_branch_only"),
    ("prediction.temperature_c", 18.5, "C2", "temperature_c_mismatch"),
    ("observation.radio_mode", "LoRaWAN SF12", "C3", "radio_mode_mismatch"),
    ("observation.voltage_trace", "?", "C4", "C4_incomplete"),
    ("observation.years", 0, "C5", "zero_observed_duration"),
    ("observation.status", "unknown", "C5", "failure_unconfirmed"),
    ("observation.success_rule", "n/a", "C6", "C6_incomplete"),
    ("observation.cells", "nr", "C7", "C7_incomplete"),
    ("prediction.inputs_ref", "", "C8", "C8_incomplete"),
    ("prediction.independent_test", "False", "C9", "independence_unconfirmed"),
    ("observation.test_provenance", "bench A node 1 cell 1 trace 1", "C9", "shared_input_and_test")
])
def test_classification(tmp_path, pair, field, value, category, reason):
    result = audit_batch(make_csv(tmp_path, {**record(pair), field: value}))
    assert {"category": category, "reason": reason, "rows": 1} in result["conflicts"]
    assert result["records"][0]["signed_error_pct"] is None


def test_conflict_blocks_complete_data(tmp_path, pair):
    row = {**record(pair), "conflict.C3": "sleep 3585 or 45 s", "conflict.C9": "overlap"}
    result = audit_batch(make_csv(tmp_path, row))["records"][0]
    assert result["blockers"] == ["C3_conflict", "C9_conflict"]
    assert result["checklist"][2]["conflict"] == row["conflict.C3"]
    assert all(item["coverage"] == "R" for item in result["checklist"])
    assert not result["comparable"] and result["signed_error_pct"] is None


@pytest.mark.parametrize("content,match", [
    ("", "needs name"), ("name,note\nX,Y", "at least one"),
    ("prediction.days\n1", "needs name"), ("name,prediction.days\n", "no data"),
    ("name,prediction.days, name\nx,1,x", "duplicate CSV"),
    ("name,prediction.days,conflict.C10\nx,1,A", "unknown CSV"),
    ("name,prediction.days,prediction.status\nx,1,failed", "unknown CSV"),
    ("name,prediction.days\nx,1\n x ,2", "duplicate name"),
    ("name,prediction.days\n ,1", "nonempty string"),
    ("name,prediction.days\nx", "expected 2"),
    ("name,prediction.days\nx,1,2", "expected 2"),
    ('name,prediction.days\nx,"1', "CSV line 2"),
    ("name,prediction.days,prediction.years\nx,1,1", "supply either"),
    ("name,observation.years,observation.days\nx,1,1", "supply either"),
])
def test_malformed_csv(tmp_path, content, match):
    path = tmp_path / "invalid.csv"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match=match):
        audit_batch(path)


@pytest.mark.parametrize("field,value", [
    ("observation.years", "NaN"), ("prediction.days", "infinity"),
    ("observation.eol_v", "2.1V"), ("observation.years", "1e9999"),
    ("prediction.days", "-1"), ("prediction.temperature_c", "-274"),
    ("prediction.independent_test", "yes"), ("observation.runs", "1.2"),
    ("observation.devices", "0"), ("observation.transactions", "-1"),
    ("prediction.boundary", "battery_voltage"), ("observation.years", "1e-999"),
])
def test_bad_values_include_line(tmp_path, field, value):
    path = make_csv(tmp_path, {"name": "a", field: ""}, {"name": "b", field: value})
    with pytest.raises(ValueError, match="CSV line 3"):
        audit_batch(path)


@pytest.mark.parametrize("fmt", ["md", "html", "json"])
def test_batch_report(tmp_path, fmt):
    dest = tmp_path / f"paper.{fmt}"
    run = invoke(PAPERS, "-f", fmt, "-o", dest)
    assert run.returncode == 1 and not run.stderr and not run.stdout
    data = dest.read_text(encoding="utf-8")
    assert all(key in data for key in ("Batch summary", "C3_conflict", "3540", "10.3390/s24175770"))
    if fmt == "json":
        assert json.loads(data) == audit_batch(PAPERS)
    else:
        assert data.count("Point error withheld") == 3 and "Conflict counts" in data
        if fmt == "html":
            assert "<table>" in data and "<script" not in data


def test_cli_success():
    run = invoke(DEMO, "-f", "json")
    assert run.returncode == 0 and json.loads(run.stdout)["summary"]["comparable"] == 2


def test_bad_row_preserves_existing_output(tmp_path):
    path = make_csv(tmp_path, {"name": "A", "prediction.days": 2},
                    {"name": "B", "prediction.days": "bad"})
    dest = tmp_path / "old.md"
    dest.write_text("old", encoding="utf-8")
    run = invoke(path, "-o", dest)
    assert run.returncode == 2 and not run.stdout
    assert "CSV line 3" in run.stderr and "Traceback" not in run.stderr
    assert dest.read_text(encoding="utf-8") == "old"


def test_binary_csv_fails_cleanly(tmp_path):
    raw = tmp_path / "bad.csv"
    raw.write_bytes(b"name,prediction.days\n\xff,1")
    run = invoke(raw)
    assert run.returncode == 2 and "Traceback" not in run.stderr


def test_escaping_and_censoring(tmp_path, capsys):
    path = make_csv(tmp_path, {"name": "a|b", "observation.status": "right_censored",
                               "observation.days": 365.25, "doi": "<i>bad</i>",
                               "note": "<img src=x>", "conflict.C5": "<script>stop()</script>"})
    assert main(["audit-batch", str(path), "-f", "html"]) == 1
    html = capsys.readouterr().out
    assert all(tag not in html for tag in ("<script>", "<img", "<i>"))
    assert "at least 1" in html and "&lt;script&gt;" in html
    assert main(["audit-batch", str(path)]) == 1
    assert "a\\|b" in capsys.readouterr().out


def test_overwrite_input(tmp_path):
    path = make_csv(tmp_path, {"name": "A", "prediction.days": 2})
    before = path.read_bytes()
    assert invoke(path, "-o", path).returncode == 2
    assert path.read_bytes() == before
