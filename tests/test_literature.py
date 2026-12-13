import csv
import json
import runpy
import subprocess
import sys
from xml.etree import ElementTree as ET

import pytest

from conftest import EXAMPLES
from iot_batt_audit import audit_batch

DOCS = EXAMPLES.parent / "docs"
CASES = EXAMPLES / "literature_cases"
REPLAY = runpy.run_path(str(DOCS / "literature.py"))


def test_chavanne_replay():
    c = REPLAY["load"]("chavanne")
    result = REPLAY["chavanne"](c)
    assert result["reported_gap_days"] == 230
    assert result["eq2_days"] == pytest.approx(11000 / (24 * (0.16 + 508/600)))
    assert result["eq3_days"] == pytest.approx(11000 / (24 * 0.999))
    assert result["reported_ideal_days"] == 450
    assert result["reported_operation_days"] == 220
    c["eq2"]["points_h"] = 12
    with pytest.raises(ValueError, match="six samples"):
        REPLAY["chavanne"](c)


def test_ragnoli_budget():
    result = REPLAY["ragnoli"](REPLAY["load"]("ragnoli"))
    assert result["reported_mah_day"] == 3.56
    assert result["text"]["mah_day"] == pytest.approx(3.9524)
    assert result["before_eq2"]["mah_day"] == pytest.approx(3.5748)
    assert result["text"]["unallocated_s"] == 0
    assert result["before_eq2"]["unallocated_s"] == 3540


def test_evidence_not_promoted_to_validation():
    batch = audit_batch(CASES / "cases.csv")
    assert batch["summary"] == dict(total=3, comparable=0, blocked=3, right_censored=0)
    c, r, b = batch["records"]
    assert all(rec["signed_error_pct"] is rec["absolute_error_pct"] is None
               for rec in batch["records"])
    assert c["predicted_years"] == pytest.approx(450/365.25)
    assert c["observed_years"] == pytest.approx(220/365.25)
    assert c["observation_status"] == "unknown" and "failure_unconfirmed" in c["blockers"]
    assert "C3_conflict" in r["blockers"] and r["observed_years"] is None
    assert b["observation_boundary"] == "battery_input"
    assert b["prediction_boundary"] == "rf_only"
    assert b["observed_years"] == pytest.approx(166.5 / 8766)
    assert {"hardware_mismatch", "prediction_branch_only"} <= set(b["blockers"])


def test_doi_and_locations():
    with (CASES / "cases.csv").open(encoding="utf-8", newline="") as stream:
        refs = [row["doi"] for row in csv.DictReader(stream)]
    branch = REPLAY["load"]("boundary")
    for i, source in enumerate([REPLAY["load"]("chavanne"), REPLAY["load"]("ragnoli"),
                                branch["branch"], branch["battery"]]):
        assert source["doi"].startswith("10.") and source["doi"] in refs[min(i, 2)]
        assert "Fig" in source["source"]


def test_chart_sorted_and_scaled():
    p = REPLAY["load"]("chavanne")["eq2"]
    spans = REPLAY["tornado"](p)
    assert len(spans) == 6 and spans[0][0] == "Pack energy (Wh)"
    assert spans[0][1] == pytest.approx(0.2*REPLAY["days"](p))
    assert spans == sorted(spans, key=lambda row: -sum(row[1:]))
    svg = ET.parse(DOCS / "tornado_sensitivity.svg")
    assert svg.getroot().attrib["role"] == "img"
    widths = [float(rect.attrib["width"]) for rect in svg.findall("{*}rect")[1:]]
    changes = [number for row in spans for number in row[1:]]
    assert widths == pytest.approx([250*v/max(changes) for v in changes], abs=.001)


def test_literature_artifacts_are_current():
    proc = subprocess.run([sys.executable, str(DOCS / "literature.py"), "--check"],
                          check=True, capture_output=True, encoding="utf-8", timeout=15)
    replay = json.loads(proc.stdout)
    assert replay["boundary"] == {"radio_v": 3.3, "other_system_days": 6.9375}


def test_demo_self_contained():
    page = (DOCS / "demo_interactive.html").read_text(encoding="utf-8")
    assert page.count("<script>") == 1
    assert "default-src 'none'" in page and "10.1080/19648189.2022.2135026" in page
    assert not any(ref in page.lower() for ref in ["http:", "https:", " src=", "@import", "fetch("])
