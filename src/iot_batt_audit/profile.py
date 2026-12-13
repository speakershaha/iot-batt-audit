"""Strict profile schema. Units are part of each field name."""
from copy import deepcopy
from math import isfinite

BOUNDARIES = ("battery_input", "converter_output", "mcu_rf", "datasheet")
BATTERY = ("capacity_mah", "usable_fraction", "nominal_v", "full_v", "empty_v",
           "cutoff_v", "resistance_ohm", "self_discharge_per_year")
LOAD = ("period_s", "sleep_ma", "sense_ms", "sense_ma", "tx_ms", "tx_ma",
        "rx_ms", "rx_ma")
RADIO = ("confirmed_fraction", "retry_probability", "max_retries", "ack_ms",
         "adr_airtime_factor")
DCDC = ("output_v", "light_efficiency", "curve")
VARIABLES = {"battery." + key for key in BATTERY if key not in ("nominal_v", "full_v", "empty_v")}
VARIABLES.update("load." + key for key in LOAD)
VARIABLES.update("radio." + key for key in RADIO)
VARIABLES.update(("converter.light_efficiency", "converter.iq_ua", "other_ma"))


def keys(data, required, optional=(), where="profile"):
    if not isinstance(data, dict) or not all(isinstance(k, str) for k in data):
        raise ValueError(f"{where} must be an object with string keys")
    missing = set(required) - data.keys()
    unexpected = data.keys() - set(required) - set(optional)
    if missing:
        raise ValueError(f"{where}: missing {sorted(missing)}")
    if unexpected:
        raise ValueError(f"{where}: unknown {sorted(unexpected)}")


def number(x, name, *, positive=False, maximum=1e12, minimum=0):
    if (type(x) not in (int, float) or not minimum <= x <= maximum
            or not isfinite(x) or (positive and x <= 0) or (x and abs(x) < 1e-12)):
        raise ValueError(f"invalid {name}: {x!r}")
    return x


def validate(p):
    keys(p, ("name", "boundary", "battery", "load", "radio"),
         ("converter", "other_ma", "ranges", "temperature_c"))
    if not isinstance(p["name"], str) or not p["name"].strip():
        raise ValueError("name must be a non-empty string")
    if "temperature_c" in p:
        number(p["temperature_c"], "temperature_c", minimum=-273.15)
    boundary = p["boundary"]
    if boundary not in BOUNDARIES:
        raise ValueError(f"boundary must be one of {BOUNDARIES}")
    b, load, radio = p["battery"], p["load"], p["radio"]
    keys(b, BATTERY, where="battery")
    for key in BATTERY:
        number(b[key], key, positive=key != "resistance_ohm" and key != "self_discharge_per_year")
    if not b["empty_v"] <= b["nominal_v"] <= b["full_v"] or b["empty_v"] == b["full_v"]:
        raise ValueError("require empty_v <= nominal_v <= full_v with nonzero span")
    if b["usable_fraction"] > 1 or b["self_discharge_per_year"] >= 1:
        raise ValueError("usable_fraction must be <= 1 and self_discharge_per_year < 1")
    keys(load, LOAD, where="load")
    for key in LOAD:
        number(load[key], key, positive=key == "period_s")
    keys(radio, RADIO, where="radio")
    for key in ("confirmed_fraction", "retry_probability"):
        number(radio[key], key, maximum=1)
    number(radio["ack_ms"], "ack_ms")
    number(radio["adr_airtime_factor"], "adr_airtime_factor", positive=True)
    if type(radio["max_retries"]) is not int or not 0 <= radio["max_retries"] <= 100:
        raise ValueError("max_retries must be an integer in [0, 100]")
    if boundary in ("mcu_rf", "datasheet"):
        if "other_ma" not in p:
            raise ValueError("declare other_ma for excluded loads, even if zero")
        number(p["other_ma"], "other_ma")
    elif "other_ma" in p:
        raise ValueError("other_ma would double count a whole-node load")
    if boundary == "battery_input":
        if "converter" in p:
            raise ValueError("converter would double count battery-side losses")
    else:
        c = p.get("converter")
        keys(c, ("kind", "iq_ua"), DCDC, "converter")
        number(c["iq_ua"], "iq_ua")
        if c["kind"] == "dcdc":
            keys(c, ("kind", "iq_ua", *DCDC), where="converter")
            number(c["output_v"], "output_v", positive=True)
            number(c["light_efficiency"], "light_efficiency", positive=True, maximum=1)
            if not isinstance(c["curve"], list) or not c["curve"]:
                raise ValueError("curve must contain [output_mA, efficiency] knots")
            prev = 0
            for point in c["curve"]:
                if not isinstance(point, list) or len(point) != 2:
                    raise ValueError("expected [output_mA, efficiency]")
                ma, eta = point
                if number(ma, "curve mA") <= prev:
                    raise ValueError("curve currents must increase from above zero")
                number(eta, "curve efficiency", positive=True, maximum=1)
                prev = ma
        elif c["kind"] == "ldo":
            keys(c, ("kind", "iq_ua"), where="converter")
        else:
            raise ValueError("converter.kind must be dcdc or ldo")
    ranges = p.get("ranges", {})
    keys(ranges, (), VARIABLES, "ranges")
    for path, endpoints in ranges.items():
        if not isinstance(endpoints, list) or len(endpoints) != 2:
            raise ValueError(f"expected two endpoints for {path}")
        base = value(p, path)
        for x in endpoints:
            number(x, path)
        if not min(endpoints) <= base <= max(endpoints):
            raise ValueError(f"range must bracket {path}")


def _slot(p, path):
    obj = p
    if "." in path:
        group, key = path.split(".")
        obj = p.get(group, {})
    else:
        key = path
    if key not in obj:
        raise ValueError(f"range refers to absent parameter: {path}")
    return obj, key


def value(p, path):
    obj, key = _slot(p, path)
    return obj[key]


def varied(p, changes):
    result = deepcopy(p)
    result.pop("ranges", None)
    for path, x in changes.items():
        obj, key = _slot(result, path)
        obj[key] = x
    validate(result)
    return result
