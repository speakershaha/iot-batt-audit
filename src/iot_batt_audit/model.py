"""Piecewise constant loads, static conversion, exponential self-discharge."""
from math import fsum, log1p

from .profile import validate, value, varied

HOURS_PER_YEAR = 365.25 * 24


def efficiency(c, ma):
    """Linear interpolation from zero mA. Clamp above the last knot."""
    x0, y0 = 0.0, c["light_efficiency"]
    for x1, y1 in c["curve"]:
        if ma <= x1:
            t = (ma - x0) / (x1 - x0)
            return (1 - t) * y0 + t * y1
        x0, y0 = x1, y1
    return y0


def _input_ma(p, measured):
    if p["boundary"] == "battery_input":
        return measured
    ma = measured + p.get("other_ma", 0)
    c = p["converter"]
    if c["kind"] == "dcdc":
        ma = ma * c["output_v"] / (p["battery"]["nominal_v"] * efficiency(c, ma))
    return ma + c["iq_ua"] / 1000


def _schedule(p, ideal=False):
    load, r = p["load"], p["radio"]
    period = load["period_s"] * 1000
    confirmed = 0 if ideal or not load["tx_ms"] else r["confirmed_fraction"]
    fail = r["retry_probability"]
    cap = r["max_retries"] if confirmed and fail else 0
    attempts = 1 + confirmed * fsum(fail ** n for n in range(1, cap + 1))
    success = confirmed * (1 - fail ** (cap + 1))
    tx = load["tx_ms"] * (1 if ideal else r["adr_airtime_factor"])
    ack = r["ack_ms"] if success else 0
    # Even a successful last attempt must fit. A failed uplink still listens.
    if load["sense_ms"] + (cap + 1) * (tx + load["rx_ms"]) + ack > period:
        raise ValueError("active time exceeds period_s in the worst allowed cycle")
    times = {"sense": load["sense_ms"], "tx": attempts * tx,
             "rx": attempts * load["rx_ms"] + success * ack}
    times["sleep"] = max(0, period - fsum(times.values()))
    return ({k: ms / period for k, ms in times.items()}, attempts if tx else 0, success)


def _years(initial, reserve, average_ma, annual_loss):
    """Solve dQ/dyear = -a - kQ, stopping at Q=reserve. None means unbounded."""
    if reserve >= initial:
        return 0.0
    a = average_ma * HOURS_PER_YEAR
    k = -log1p(-annual_loss)
    if not k:
        return (initial - reserve) / a if a else None
    denominator = a + k * reserve
    if not denominator:
        return None
    return log1p(k * (initial - reserve) / denominator) / k


def _ideal(p):
    fractions, _, _ = _schedule(p, ideal=True)
    avg = fsum(d * p["load"][s + "_ma"] for s, d in fractions.items())
    return {"average_ma": avg, "years": _years(p["battery"]["capacity_mah"], 0, avg, 0)}


def _reserve(b, sag):
    threshold = b["cutoff_v"] + sag
    return max(0, min((threshold - b["empty_v"]) / (b["full_v"] - b["empty_v"]), 1))


def _run(p):
    b = p["battery"]
    fractions, attempts, success = _schedule(p)
    states = {}
    for name, duty in fractions.items():
        if duty:
            current = _input_ma(p, p["load"][name + "_ma"])
            states[name] = {"duty": duty, "input_ma": current, "mean_ma": duty * current}
    mean = fsum(s["mean_ma"] for s in states.values())
    peak = max(s["input_ma"] for s in states.values())
    sag = peak * b["resistance_ohm"] / 1000
    reserve = _reserve(b, sag)
    initial = b["capacity_mah"] * b["usable_fraction"]
    years = _years(initial, initial * reserve, mean, b["self_discharge_per_year"])
    reason = ("immediate_cutoff" if reserve == 1 else "unbounded" if years is None
              else "pulse_cutoff" if reserve and sag else "voltage_cutoff" if reserve else "capacity")
    return {"years": years, "average_ma": mean, "peak_ma": peak, "sag_v": sag,
            "reserve_fraction": reserve, "initial_mah": initial, "eol": reason,
            "attempts_per_cycle": attempts, "acks_per_cycle": success,
            "tx_duty": fractions["tx"], "states": states}


def _order(years):
    return float("inf") if years is None else years


def _delta(new, base):
    return None if new is None or base is None else new - base


def _study(p):
    validate(p)
    base = _run(p)
    years = base["years"]
    rows, changes = [], {}
    for path, (good, bad) in p.get("ranges", {}).items():
        left = _run(varied(p, {path: good}))["years"]
        right = _run(varied(p, {path: bad}))["years"]
        if not _order(left) >= _order(years) >= _order(right):
            raise ValueError(f"{path}: supply [favorable, adverse] in lifetime order")
        changes[path] = bad
        rows.append({"parameter": path, "baseline": value(p, path),
                     "favorable": good, "adverse": bad,
                     "favorable_years": left, "adverse_years": right,
                     "gain_years": _delta(left, years), "loss_years": _delta(years, right),
                     "span_years": 0 if left == right else _delta(left, right)})
    rows.sort(key=lambda row: _order(row["span_years"]), reverse=True)
    return base, rows, changes


def estimate(profile):
    """Compare naive single-attempt accounting with two explicit scenarios."""
    base, rows, changes = _study(profile)
    stressed = _run(varied(profile, changes))
    if _order(stressed["years"]) > _order(base["years"]):
        raise ValueError("combined adverse settings increase lifetime")
    warnings = []
    if profile["boundary"] == "mcu_rf":
        warnings.append("Branch only. Check other_ma and unmeasured switched loads.")
    if profile["boundary"] == "datasheet":
        warnings.append("Specification inputs only. No measured whole-node current.")
    if not rows:
        warnings.append("No ranges supplied. Adverse and adjusted settings coincide.")
    if not base["years"] or not stressed["years"]:
        warnings.append("Check EOL. Zero means immediate cutoff, null means unbounded.")
    return {"name": profile["name"], "boundary": profile["boundary"],
            "temperature_c": profile.get("temperature_c"), "ideal": _ideal(profile),
            "adjusted": base, "adverse": stressed, "adverse_inputs": changes,
            "interval_years": [stressed["years"], base["years"]], "warnings": warnings}


def _budget_steps(p, base):
    """Walk from the ideal to the adjusted budget in a fixed, explicit order."""
    b = p["battery"]
    nominal = b["capacity_mah"]
    usable = base["initial_mah"]
    loss = b["self_discharge_per_year"]
    steps = []

    def add(label, ma, capacity=nominal, annual_loss=0, reserve=0):
        years = _years(capacity, capacity * reserve, ma, annual_loss)
        change = _delta(years, steps[-1]["years"]) if steps else None
        steps.append({"step": label, "average_ma": ma, "years": years, "change_years": change})

    add("Ideal", _ideal(p)["average_ma"])
    raw = fsum(row["duty"] * p["load"][name + "_ma"] for name, row in base["states"].items())
    add("Retries, ACK and ADR", raw)
    if "other_ma" in p:
        raw += p["other_ma"]
        add("Excluded rail loads", raw)
    mean = base["average_ma"]
    if "converter" in p:
        c = p["converter"]
        if c["kind"] == "dcdc":
            add("Voltage ratio", raw * c["output_v"] / b["nominal_v"])
            # Recompute without Iq to avoid subtracting nearly equal currents.
            no_iq = {**p, "converter": {**c, "iq_ua": 0}}
            add("Conversion efficiency", fsum(
                row["duty"] * _input_ma(no_iq, p["load"][name + "_ma"])
                for name, row in base["states"].items()))
        add("Quiescent current", mean)
    add("Usable capacity", mean, usable)
    add("Self-discharge", mean, usable, loss)
    add("Static cutoff", mean, usable, loss, _reserve(b, 0))
    add("Pulse sag", mean, usable, loss, base["reserve_fraction"])
    return steps


def sensitivity(profile):
    """Separate fixed-order budget changes from one-at-a-time parameter spans."""
    base, rows, _ = _study(profile)
    return {"name": profile["name"], "baseline_years": base["years"],
            "tornado": rows, "budget_steps": _budget_steps(profile, base)}
