import pytest

from iot_batt_audit import audit_pair


def test_complete_case(pair):
    result = audit_pair(pair)
    assert result["comparable"]
    assert result["signed_error_pct"] == pytest.approx(20)
    assert result["absolute_error_pct"] == pytest.approx(20)
    assert [c["id"] for c in result["checklist"]] == [f"C{i}" for i in range(1, 10)]
    assert all(c["coverage"] == "R" for c in result["checklist"])
    pair["prediction"]["years"] = 0.7
    assert audit_pair(pair)["signed_error_pct"] == pytest.approx(-30)


@pytest.mark.parametrize("side,key,bad,reason", [
    ("observation", "hardware", "rev B", "hardware_mismatch"),
    ("prediction", "boundary", "mcu_rf", "prediction_branch_only"),
    ("observation", "boundary", "converter_output", "observation_not_battery_input"),
    ("observation", "boundary", "datasheet", "observation_not_battery_input"),
    ("observation", "status", "unknown", "failure_unconfirmed"),
    ("observation", "status", "right_censored", "right_censored"),
    ("observation", "years", 0, "zero_observed_duration"),
    ("prediction", "independent_test", False, "independence_unconfirmed"),
    ("prediction", "workload", "10 s", "workload_mismatch"),
    ("prediction", "eol_v", 2, "eol_v_mismatch"),
    ("observation", "eol_v", None, "missing_eol_threshold"),
    ("observation", "temperature_c", 4, "temperature_c_mismatch"),
    ("observation", "charging", "harvester", "charging_mismatch"),
    ("observation", "success_rule", "", "C6_incomplete"),
    ("prediction", "output_ref", "NR", "C8_incomplete"),
])
def test_blocked_pairs(pair, side, key, bad, reason):
    pair[side][key] = bad
    r = audit_pair(pair)
    assert not r["comparable"] and reason in r["blockers"]
    assert r["signed_error_pct"] is r["absolute_error_pct"] is None
    assert r["observed_is_lower_bound"] == (bad == "right_censored")


def test_reused_trace_overrules_flag(pair):
    pair["prediction"]["input_provenance"] = pair["observation"]["test_provenance"]
    assert "shared_input_and_test" in audit_pair(pair)["blockers"]


def test_partial_empty_and_multiple_reasons(pair):
    pair["observation"] = {"years": 2, "status": "right_censored", "hardware": "rev B"}
    result = audit_pair(pair)
    assert {"hardware_mismatch", "right_censored", "missing_eol_threshold"} <= set(result["blockers"])
    assert result["checklist"][3]["coverage"] == "NR"
    assert result["checklist"][4]["coverage"] == "P"
    assert "observation.test_provenance" in result["checklist"][8]["missing"]
    assert result["observed_years"] == 2 and result["observed_is_lower_bound"]


@pytest.mark.parametrize("field,bad", [
    ("years", True), ("years", -0.1), ("runs", 1.1), ("hardware", []),
    ("log_ref", {}), ("boundary", "unknown-port"), ("eol_v", float("inf")),
])
def test_invalid_values(pair, field, bad):
    pair["observation"][field] = bad
    with pytest.raises(ValueError):
        audit_pair(pair)
