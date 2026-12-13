"""Static reports. Each table uses the same results as JSON."""
from html import escape
import json

STYLE = """
body{font:16px/1.5 system-ui;color:#152d40;max-width:68rem;margin:3rem auto;padding:0 1rem}
h1,h2{color:#10685e}h2{border-top:2px solid #b7d5da;padding-top:1rem}
div{overflow:auto}table{border-collapse:collapse;font-variant-numeric:tabular-nums;width:100%}
td,th{padding:.5rem .75rem;text-align:left;border-bottom:1px solid #d4dee7}
th{background:#e7f3f4}tr:nth-child(even){background:#f6fafb}
.loss,.gain{display:inline-block;width:75px}.loss{text-align:right;border-right:1px solid #222}
i{display:inline-block;height:.65rem;background:#b54826}.gain i{background:#107568}
"""


def _fmt(val):
    if val is None:
        return "n/a"
    if isinstance(val, float):
        return f"{val:.6g}"
    return str(val)


def _years(val):
    return "unbounded" if val is None else _fmt(val)


def _safe(val, html):
    s = escape(" ".join(_fmt(val).splitlines()))
    if not html:
        for ch in "\\|`*[]!~#":
            s = s.replace(ch, "\\" + ch)
    return s


def _tables(report):
    if "records" in report:
        summary = report["summary"]
        yield (["Records", "Comparable", "Blocked", "Right censored"],
               [[summary[k] for k in ("total", "comparable", "blocked", "right_censored")]])
        yield (["ID", "Reporting item", "R", "P", "NR"],
               [[c["id"], c["item"], *[report["coverage"][c["id"]][key] for key in ("R", "P", "NR")]]
                for c in report["records"][0]["checklist"]])
        if report["conflicts"]:
            yield "Conflict counts overlap. One record can have several blockers."
            yield (["Category", "Reason", "Rows"],
                   [[c["category"], c["reason"], c["rows"]] for c in report["conflicts"]])
        else:
            yield "No conflicts recorded."
        yield (["Record", "Comparable", "Blockers", "Signed error %"],
               [[r["name"], "yes" if r["comparable"] else "no", len(r["blockers"]),
                 r["signed_error_pct"]] for r in report["records"]])
    elif "ideal" in report:
        yield f"Boundary = {report['boundary']}   |   Temperature (C) = {_fmt(report['temperature_c'])}"
        yield (["Scenario", "Mean mA", "Years", "EOL", "Peak mA", "Sag V", "Reserve %"],
               [[k, row["average_ma"], _years(row["years"]), row.get("eol", "nominal"),
                 row.get("peak_ma"), row.get("sag_v"),
                 100 * row["reserve_fraction"] if "reserve_fraction" in row else None]
                for k in ("ideal", "adjusted", "adverse") for row in [report[k]]])
        low, high = report["interval_years"]
        yield f"Scenario interval (years) = {_years(low)} to {_years(high)}. No probability coverage implied."
        yield (["Adjusted state", "Duty %", "Battery mA", "Contribution mA"],
               [[k, 100 * v["duty"], v["input_ma"], v["mean_ma"]]
                for k, v in report["adjusted"]["states"].items()])
        a = report["adjusted"]
        yield f"Expected TX attempts = {_fmt(a['attempts_per_cycle'])}, ACKs = {_fmt(a['acks_per_cycle'])} per cycle."
        if report["adverse_inputs"]:
            yield "Adverse settings   " + ", ".join(f"{k}={_fmt(v)}" for k, v in report["adverse_inputs"].items())
        yield from report["warnings"]
    elif "tornado" in report:
        yield "From ideal to adjusted. Each change is relative to the previous row and depends on step order."
        yield (["Step", "Mean mA", "Years", "Change (y)"],
               [[r["step"], r["average_ma"], _years(r["years"]), r["change_years"]]
                for r in report["budget_steps"]])
        if not report["tornado"]:
            yield "Supply ranges to add a one-at-a-time tornado ranking."
            return
        yield f"Baseline = {_years(report['baseline_years'])} years. Sorted by one-at-a-time span. Do not sum."
        yield (["Parameter", "Favorable", "Base", "Adverse", "Loss (y)", "Gain (y)", "Span (y)"],
               [[r[k] for k in ("parameter", "favorable", "baseline", "adverse",
                                 "loss_years", "gain_years", "span_years")] for r in report["tornado"]])
    else:
        if "doi" in report:
            yield "DOI  " + report["doi"]
        if "note" in report:
            yield report["note"]
        for check in report["checklist"]:
            if "conflict" in check:
                yield f"{check['id']} conflict ? {check['conflict']}"
        yield "Comparable" if report["comparable"] else "Point error withheld"
        observed = _fmt(report["observed_years"])
        if report["observed_is_lower_bound"] and report["observed_years"] is not None:
            observed = "at least " + observed
        yield (["Prediction (y)", "Observation (y)", "Signed error %", "Absolute error %"],
               [[report["predicted_years"], observed, report["signed_error_pct"], report["absolute_error_pct"]]])
        yield (f"Prediction boundary = {_fmt(report['prediction_boundary'])}, "
               f"observation boundary = {_fmt(report['observation_boundary'])}, "
               f"status = {_fmt(report['observation_status'])}")
        if report["blockers"]:
            yield "Blocked by " + ", ".join(report["blockers"])
        if report["mismatches"]:
            yield (["Mismatch", "Prediction", "Observation"],
                   [[r["field"], r["prediction"], r["observation"]] for r in report["mismatches"]])
        yield (["ID", "Reporting item", "Coverage", "Missing"],
               [[r["id"], r["item"], r["coverage"], ", ".join(r["missing"]) or "-"]
                for r in report["checklist"]])
        yield "R = fields supplied, P = partial, NR = missing. Metadata only. Verify source evidence separately."


def _table(header, rows, html):
    if not html:
        lines = ["| " + " | ".join(_safe(x, False) for x in row) + " |" for row in [header, *rows]]
        lines.insert(1, "|" + "---|" * len(header))
        return "\n".join(lines)
    tornado = header[0] == "Parameter"
    if tornado:
        scale = max((v or 0 for row in rows for v in row[4:6]), default=0) or 1
        header = [*header, "Loss | Gain"]
    lines = ["<div><table><thead><tr>" + "".join(f"<th>{x}</th>" for x in header) +
             "</tr></thead><tbody>"]
    for row in rows:
        cells = "".join(f"<td>{_safe(x, True)}</td>" for x in row)
        if tornado:
            bars = "".join(f'<span class="{cls}"><i style="width:{100 * (value or 0) / scale:.2f}%"></i></span>'
                           for cls, value in zip(("loss", "gain"), row[4:6]))
            cells += f'<td style="white-space:nowrap">{bars}</td>'
        lines.append(f"<tr>{cells}</tr>")
    return "".join(lines) + "</tbody></table></div>"


def render(result, fmt):
    if fmt == "json":
        return json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    html = fmt == "html"
    title = "IoT battery audit"
    lines = [f'<!doctype html><html lang="en"><meta charset="utf-8">'
             f'<meta name="viewport" content="width=device-width,initial-scale=1">'
             f'<title>{title}</title><style>{STYLE}</style><body><h1>{title}</h1>'
             if html else "# " + title]
    reports = result if isinstance(result, list) else [result, *result.get("records", [])]
    for report in reports:
        name = _safe(report["name"], html)
        lines.append(f"<h2>{name}</h2>" if html else "## " + name)
        for block in _tables(report):
            if isinstance(block, str):
                s = _safe(block, html)
                lines.append(f"<p>{s}</p>" if html else s)
            else:
                lines.append(_table(*block, html))
    if html:
        lines.append("</body></html>")
    return "\n\n".join(lines) + "\n"
