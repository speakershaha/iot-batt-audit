from copy import deepcopy
from math import expm1, log

import pytest

from conftest import example
from iot_batt_audit import estimate, sensitivity
from iot_batt_audit.model import efficiency

YEAR = 8766


def test_lossless_limit(ideal):
    result = estimate(ideal)
    ma = (0.2 * 12 + 0.24 * 48 + 0.16 * 11 + 899.4 * 0.01) / 900
    assert result["ideal"]["average_ma"] == pytest.approx(ma)
    assert result["adjusted"]["years"] == pytest.approx(2400 / (YEAR * ma))
    assert result["adjusted"] == result["adverse"]
    assert result["adjusted"]["eol"] == "capacity"


def test_zero_duty_including_self_discharge_and_iq(ideal):
    ideal["load"].update(sense_ms=0, tx_ms=0, rx_ms=0, sleep_ma=0)
    ideal["converter"]["iq_ua"] = 7
    ideal["radio"]["confirmed_fraction"] = 1
    ideal["battery"].update(self_discharge_per_year=0.04, resistance_ohm=1)
    r = estimate(ideal)
    assert r["ideal"]["years"] is None
    a = r["adjusted"]
    assert a["attempts_per_cycle"] == a["acks_per_cycle"] == 0
    assert a["peak_ma"] == a["average_ma"] == 0.007
    assert list(a["states"]) == ["sleep"]
    # Substitute model time into the independent charge trajectory.
    k = -log(0.96)
    q = 2400 + (2400 + 0.007 * YEAR / k) * expm1(-k * a["years"])
    assert q == pytest.approx(2400 * 7e-6 / 1.05)


def test_no_load_limit(ideal):
    ideal["load"].update(sense_ms=0, tx_ms=0, rx_ms=0, sleep_ma=0)
    ideal["battery"].update(self_discharge_per_year=0.1)
    assert estimate(ideal)["adjusted"]["eol"] == "unbounded"
    ideal["battery"]["cutoff_v"] = 3.125
    assert estimate(ideal)["adjusted"]["years"] == pytest.approx(log(0.5) / log(0.9))
    assert estimate(ideal)["adjusted"]["eol"] == "voltage_cutoff"
    ideal["battery"]["self_discharge_per_year"] = 0
    assert estimate(ideal)["adjusted"]["years"] is None


def test_linear_curve_and_clamping(soil):
    c = soil["converter"]
    for ma, eta in [(0, 0.55), (0.05, 0.67), (0.1, 0.79), (100, 0.93)]:
        assert efficiency(c, ma) == pytest.approx(eta)


def test_state_power_and_charge_balance(soil):
    r = estimate(soil)["adjusted"]
    states = r["states"]
    c = soil["converter"]
    assert sum(s["duty"] for s in states.values()) == pytest.approx(1)
    assert sum(s["mean_ma"] for s in states.values()) == pytest.approx(r["average_ma"])
    for key, s in states.items():
        out = soil["load"][key + "_ma"] + soil["other_ma"]
        assert (s["input_ma"] - 0.009) * 3.6 * efficiency(c, out) == pytest.approx(out * 3.3)


def test_ldo_current_and_other_load(ideal):
    ideal["other_ma"] = 0.2
    ideal["converter"] = {"kind": "ldo", "iq_ua": 10}
    r = estimate(ideal)
    assert r["adjusted"]["average_ma"] == pytest.approx(r["ideal"]["average_ma"] + 0.21)


def test_battery_input_excludes_converter(ideal):
    ideal.update(boundary="battery_input")
    ideal.pop("other_ma")
    with pytest.raises(ValueError, match="double count"):
        estimate(ideal)
    ideal.pop("converter")
    result = estimate(ideal)
    assert result["adjusted"]["years"] == result["ideal"]["years"]


def test_datasheet_warning(soil):
    soil["boundary"] = "datasheet"
    assert "Specification" in estimate(soil)["warnings"][0]
    soil.pop("other_ma")
    with pytest.raises(ValueError, match="other_ma"):
        estimate(soil)


def test_peak_cutoff_and_unused_states(ideal):
    ideal["battery"]["resistance_ohm"] = 25
    r = estimate(ideal)["adjusted"]
    assert r["years"] == 0 and r["eol"] == "immediate_cutoff"
    ideal["load"]["tx_ms"] = 0
    r = estimate(ideal)["adjusted"]
    assert r["peak_ma"] == 12
    assert r["reserve_fraction"] == pytest.approx(0.3 / 1.05)
    expected = 2400 * (1 - 0.3 / 1.05) / (r["average_ma"] * YEAR)
    assert r["years"] == pytest.approx(expected)


@pytest.mark.parametrize("fail,attempts,acks", [(0, 1, 0.5), (0.5, 1.375, 0.4375), (1, 2, 0)])
def test_bounded_retries_ack_and_adr(ideal, fail, attempts, acks):
    ideal["radio"].update(confirmed_fraction=0.5, retry_probability=fail, max_retries=2,
                          ack_ms=100, adr_airtime_factor=2)
    a = estimate(ideal)["adjusted"]
    assert a["attempts_per_cycle"] == pytest.approx(attempts)
    assert a["acks_per_cycle"] == pytest.approx(acks)
    assert a["tx_duty"] == pytest.approx(attempts * 0.48 / 900)
    assert a["states"]["rx"]["duty"] == pytest.approx((attempts * 0.16 + acks * 0.1) / 900)


def test_worst_case_and_combined_stress_overflow(ideal):
    ideal["load"]["period_s"] = 1
    ideal["ranges"] = {"load.sense_ms": [200, 490], "load.tx_ms": [240, 480]}
    with pytest.raises(ValueError, match="exceeds"):
        estimate(ideal)
    ideal.pop("ranges")
    ideal["radio"].update(confirmed_fraction=1, retry_probability=0.001)
    with pytest.raises(ValueError, match="exceeds"):
        estimate(ideal)


@pytest.mark.parametrize("name,leader,adjusted", [
    ("soil", "converter.light_efficiency", 3.29570),
    ("tracker", "radio.retry_probability", 0.125742),
    ("cold", "battery.resistance_ohm", 0.803214),
])
def test_scenario_regression(name, leader, adjusted):
    profile = example(name)
    saved = deepcopy(profile)
    r = estimate(profile)
    assert r["adjusted"]["years"] == pytest.approx(adjusted, rel=1e-5)
    assert 0 < r["adverse"]["years"] < r["adjusted"]["years"] < r["ideal"]["years"]
    rows = sensitivity(profile)["tornado"]
    assert rows[0]["parameter"] == leader
    spans = [row["span_years"] for row in rows]
    assert spans == sorted(spans, reverse=True)
    for row in rows:
        assert row["span_years"] == pytest.approx(row["loss_years"] + row["gain_years"])
    assert profile == saved


@pytest.mark.parametrize("group,key,val", [
    ("battery", "capacity_mah", 0), ("battery", "empty_v", 4),
    ("battery", "self_discharge_per_year", 1), ("battery", "usable_fraction", 1.1),
    ("load", "tx_ms", -1), ("load", "period_s", False), ("load", "tx_ma", float("nan")),
    ("load", "sleep_ua", 0), ("radio", "retry_probability", 1.5),
    ("radio", "max_retries", 1.2), ("converter", "curve", [[1, 0.8], [1, 0.99]]),
    ("converter", "light_efficiency", 0), ("ranges", "load.tx_ma", [100, 150]),
    ("ranges", "load.tx_ma", [70, 30]), ("ranges", "unknown", [0, 1]),
])
def test_invalid_input(soil, group, key, val):
    soil[group][key] = val
    with pytest.raises(ValueError):
        estimate(soil)


def test_no_ranges(ideal):
    result = sensitivity(ideal)
    assert not result["tornado"]
    assert result["budget_steps"][-1]["years"] == result["baseline_years"]


@pytest.mark.parametrize("name", ["cold", "tracker", "soil"])
def test_budget_steps_close(name):
    p = example(name)
    r = estimate(p)
    steps = sensitivity(p)["budget_steps"]
    assert steps[0]["years"] == r["ideal"]["years"]
    assert steps[-1]["years"] == r["adjusted"]["years"]
    assert sum(s["change_years"] for s in steps[1:]) == pytest.approx(
        r["adjusted"]["years"] - r["ideal"]["years"])
    if name == "cold":
        assert steps[-1]["change_years"] < -2
    if name == "soil":
        assert next(s for s in steps if s["step"] == "Voltage ratio")["change_years"] > 0
