"""Conservative metadata checks for a model and a physical observation."""
from math import isclose

from .profile import BOUNDARIES, keys, number

# Key presence alone cannot verify a trace, its provenance or its contents.
CHECKLIST = {
    "C1": ("Electrical boundary", ("hardware", "boundary", "supply_path")),
    "C2": ("Battery and start", ("battery", "start_state", "temperature_c", "charging")),
    "C3": ("Workload", ("workload", "radio_mode")),
    "C4": ("Electrical data", ("current_trace", "voltage_trace", "sampling", "window")),
    "C5": ("Start and end event", ("years", "origin", "function", "eol_v",
                                   "status", "end_event", "resolution")),
    "C6": ("Service logs", ("run_id", "log_window", "success_rule", "log_ref")),
    "C7": ("Replication", ("devices", "cells", "runs", "transactions", "reuse_order")),
    "C8": ("Recalculation", ("inputs_ref", "equation_ref", "output_ref")),
    "C9": ("Fit and test provenance", ("input_provenance", "test_provenance",
                                        "independent_test")),
}
PREDICTED = {"C1", "C2", "C3", "C5", "C8", "C9"}
OBSERVED = {"C1", "C2", "C3", "C4", "C5", "C6", "C7", "C9"}
OBS_ONLY = {"status", "end_event", "resolution", "test_provenance"}
COUNTS = {"devices", "cells", "runs", "transactions"}
MATCH = ("hardware", "battery", "start_state", "temperature_c", "charging",
         "workload", "radio_mode", "origin", "function", "eol_v")
UNKNOWN = {"", "unknown", "na", "n/a", "nr", "none reported", "unreported", "?"}


def checklist_fields(code, predicted):
    if predicted:
        return [field for field in CHECKLIST[code][1] if field not in OBS_ONLY]
    if code == "C9":
        return ["test_provenance"]
    return CHECKLIST[code][1]


def _present(side, field):
    v = side.get(field)
    if v is None or (isinstance(v, str) and v.strip().lower() in UNKNOWN):
        return False
    if field in COUNTS:
        if type(v) is not int or v < (0 if field == "transactions" else 1):
            raise ValueError(f"invalid count: {field}")
    elif field == "independent_test":
        if type(v) is not bool:
            raise ValueError("independent_test must be a boolean")
    elif field == "temperature_c":
        number(v, field, minimum=-273.15)
    elif field in ("years", "eol_v"):
        number(v, field, positive=field == "eol_v")
    elif not isinstance(v, str):
        raise ValueError(f"{field} must be text")
    return True


def _validate_side(side, predicted):
    categories = PREDICTED if predicted else OBSERVED
    allowed = {field for code in categories for field in checklist_fields(code, predicted)}
    keys(side, (), allowed, "prediction" if predicted else "observation")
    for field in side:
        if (_present(side, field) and field == "boundary"
                and side[field] not in (*BOUNDARIES, "rf_only")):
            raise ValueError(f"unsupported boundary: {side[field]}")


def audit_pair(pair, *, conflicts=None):
    """Suppress point errors unless the recorded pair clears every gate."""
    keys(pair, ("name", "prediction", "observation"), where="pair")
    if not isinstance(pair["name"], str) or not pair["name"].strip():
        raise ValueError("name must be a nonempty string")
    pred, obs = pair["prediction"], pair["observation"]
    _validate_side(pred, True)
    _validate_side(obs, False)
    conflicts = {} if conflicts is None else conflicts
    keys(conflicts, (), CHECKLIST, "conflicts")
    checks, reasons = [], []
    for code, (title, _) in CHECKLIST.items():
        items = []
        for label, side, applicable in [("prediction", pred, PREDICTED),
                                        ("observation", obs, OBSERVED)]:
            if code in applicable:
                for key in checklist_fields(code, label == "prediction"):
                    items.append((label + "." + key, _present(side, key)))
        missing = [key for key, present in items if not present]
        status = "R" if not missing else "NR" if len(missing) == len(items) else "P"
        checks.append({"id": code, "item": title, "coverage": status, "missing": missing})
        if code in conflicts:
            detail = conflicts[code]
            if not isinstance(detail, str) or not detail.strip():
                raise ValueError(f"{code} conflict requires a description")
            checks[-1]["conflict"] = detail
            reasons.append(code + "_conflict")
        if missing:
            reasons.append(code + "_incomplete")

    mismatches = []
    for field in MATCH:
        if not (_present(pred, field) and _present(obs, field)):
            continue
        a, b = pred[field], obs[field]
        equal = isclose(a, b, rel_tol=0, abs_tol=1e-9) if field in ("temperature_c", "eol_v") else a == b
        if not equal:
            reasons.append(field + "_mismatch")
            mismatches.append({"field": field, "prediction": a, "observation": b})
    for label, side in (("prediction", pred), ("observation", obs)):
        boundary = side.get("boundary")
        if boundary != "battery_input":
            branch = boundary in ("mcu_rf", "rf_only")
            reasons.append(label + ("_branch_only" if branch else "_not_battery_input"))
    if not all(_present(s, "eol_v") for s in (pred, obs)):
        reasons.append("missing_eol_threshold")
    censored = obs.get("status") == "right_censored"
    if obs.get("status") != "failed":
        reasons.append("right_censored" if censored else "failure_unconfirmed")
    if obs.get("years") == 0:
        reasons.append("zero_observed_duration")
    if pred.get("independent_test") is not True:
        reasons.append("independence_unconfirmed")
    if (_present(pred, "input_provenance") and
            pred["input_provenance"] == obs.get("test_provenance")):
        reasons.append("shared_input_and_test")
    signed = None if reasons else 100 * (pred["years"] - obs["years"]) / obs["years"]
    return {"name": pair["name"], "comparable": not reasons,
            "predicted_years": pred.get("years") if _present(pred, "years") else None,
            "observed_years": obs.get("years") if _present(obs, "years") else None,
            "observed_is_lower_bound": censored, "signed_error_pct": signed,
            "absolute_error_pct": None if signed is None else abs(signed),
            "prediction_boundary": pred.get("boundary"), "observation_boundary": obs.get("boundary"),
            "observation_status": obs.get("status"), "mismatches": mismatches,
            "blockers": reasons, "checklist": checks}
