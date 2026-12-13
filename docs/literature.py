"""Replay public paper inputs, build the batch sample and draw a one-at-a-time plot."""
import argparse
import csv
from io import StringIO
import json
from pathlib import Path
from xml.etree import ElementTree as ET

DOCS = Path(__file__).resolve().parent
CASES = DOCS.parent / "examples" / "literature_cases"
PARAMETERS = {
    "energy_wh": "Pack energy (Wh)",
    "points_h": "Samples per hour",
    "measure_mj": "Sensing (mJ)",
    "self_mw": "Self-discharge (mW)",
    "tx_s": "TX duration (s)",
    "sleep_mw": "Sleep (mW)",
}


def load(name):
    return json.loads((CASES / f"{name}.json").read_text(encoding="utf-8"))


def days(p):
    """Eq. 2 substitution. mJ per sample times samples/s gives mW."""
    event = p["run_mj"] + p["measure_mj"] + p["tx_mw"] * p["tx_s"] + p["rx_mj"]
    power = p["sleep_mw"] + p["self_mw"] + p["points_h"] * event / 3600
    return p["energy_wh"] / (0.024 * power)


def chavanne(c):
    p, q = c["eq2"], c["eq3_at_six_points_h"]
    if p["points_h"] != 6:
        raise ValueError("Eq. 3 assumes six samples per hour")
    power = p["sleep_mw"] + p["self_mw"] + sum(q["fixed_mw"]) + q["tx_mw_per_s"] * p["tx_s"]
    return {"eq2_days": days(p), "eq3_days": p["energy_wh"] / (0.024 * power),
            "reported_ideal_days": c["reported_ideal_days"],
            "reported_operation_days": c["reported_operation_days"],
            "reported_gap_days": c["reported_ideal_days"] - c["reported_operation_days"]}


def ragnoli(r):
    def evaluate(sleep):
        charge = r["active_s"] * r["active_ma"] + sleep * r["sleep_ua"] / 1000
        return {"sleep_s": sleep, "unallocated_s": r["cycle_s"] - r["active_s"] - sleep,
                "mah_day": charge / 3600 * (86400 / r["cycle_s"])}
    return {"text": evaluate(r["sleep_text_s"]), "before_eq2": evaluate(r["sleep_before_eq2_s"]),
            "reported_mah_day": r["reported_mah_day"]}


def rows(c, r, b):
    a, d = chavanne(c), ragnoli(r)
    x, y = d["text"], d["before_eq2"]
    branch, battery = b["branch"], b["battery"]
    return [
        {"name": "Chavanne & Frangi / alkaline pack", "doi": c["doi"],
         "prediction.days": a["reported_ideal_days"], "observation.days": a["reported_operation_days"],
         "prediction.battery": "alkaline", "observation.battery": "alkaline",
         "prediction.workload": f'{c["eq2"]["points_h"]} points/h',
         "prediction.radio_mode": "LoRaWAN SF9 DR3",
         "prediction.inputs_ref": "chavanne.json", "prediction.equation_ref": "Eqs. 2-3",
         "prediction.output_ref": "Alkaline discussion near Figs. 10-11",
         "observation.status": "unknown",
         "note": (f'Reported {a["reported_ideal_days"]} d ideal vs {a["reported_operation_days"]} d operation. '
                  f'Gap {a["reported_gap_days"]} d. Replay Eq. 2 = {a["eq2_days"]:.2f} d, '
                  f'Eq. 3 = {a["eq3_days"]:.2f} d. Check pack history, actual traffic and service endpoint.')},
        {"name": "Ragnoli et al. / hourly budget", "doi": r["doi"],
         "prediction.workload": f'{r["active_s"]} s active per {r["cycle_s"]} s',
         "prediction.inputs_ref": "ragnoli.json", "prediction.equation_ref": "Eqs. 1-2",
         "prediction.output_ref": f'About {d["reported_mah_day"]} mAh/day',
         "conflict.C3": (f'Sleep {x["sleep_s"]} vs {y["sleep_s"]} s. '
                         f'The latter leaves {y["unallocated_s"]} s per cycle unallocated.'),
         "note": (f'Text {x["mah_day"]:.4f} vs pre-Eq. 2 {y["mah_day"]:.4f} mAh/day '
                  f'over 24 cycles. Paper ~{d["reported_mah_day"]} mAh/day. No solar credit or paired endpoint.')},
        {"name": "Measurement points / cross-paper contrast",
         "doi": branch["doi"] + " / " + battery["doi"],
         "prediction.hardware": "LR-FHSS radio", "prediction.boundary": "rf_only",
         "prediction.supply_path": f'{branch["radio_v"]} V radio, separate {branch["board_usb_v"]} V USB',
         "prediction.radio_mode": f'LR-FHSS +{branch["tx_dbm"]} dBm',
         "prediction.inputs_ref": "Radio study Fig. 5, Table 4",
         "observation.hardware": "Irrigation system", "observation.boundary": "battery_input",
         "observation.supply_path": "Battery discharge without panel",
         "observation.days": battery["discharge_h"] / 24,
         "observation.current_trace": "Irrigation Fig. 22b",
         "observation.voltage_trace": "Irrigation Fig. 22a",
         "observation.end_event": "Reported full discharge",
         "note": (f'Radio only at {branch["radio_v"]} V vs battery-side discharge over '
                  f'{battery["discharge_h"]} h in a different system. No common service endpoint.')},
    ]


def csv_text(records):
    output = StringIO(newline="")
    header = list(dict.fromkeys(k for row in records for k in row))
    writer = csv.DictWriter(output, fieldnames=header, lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    return output.getvalue()


def tornado(p):
    baseline = days(p)
    results = []
    for key, label in PARAMETERS.items():
        low, high = sorted(days({**p, key: p[key] * factor}) for factor in (0.8, 1.2))
        results.append((label, baseline - low, high - baseline))
    return sorted(results, key=lambda row: -sum(row[1:]))


def draw(p):
    chart = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox="0 0 960 438",
                       role="img", attrib={"aria-labelledby": "title desc"})
    ET.SubElement(chart, "title", id="title").text = "Sensitivity of estimated lifetime"
    ET.SubElement(chart, "desc", id="desc").text = (
        "One input varied by 20 percent in either direction. Bars show changes in days.")

    def tag(kind, **attrs):
        return ET.SubElement(chart, kind, {k.replace("_", "-"): str(v) for k, v in attrs.items()})

    ink, muted, warm, cool = "#102e37", "#46636b", "#b64219", "#007467"

    def text(x, y, value, color=ink, size=17, weight=500, anchor="start"):
        tag("text", x=x, y=y, font_family="Arial, sans-serif", font_size=size, font_weight=weight,
            text_anchor=anchor, fill=color).text = value

    tag("rect", width=960, height=438, fill="#f7faf9", rx=15)
    text(30, 44, "What moves the lifetime estimate?", size=27, weight=700)
    text(930, 43, f"{days(p):.2f} d baseline", cool, 22, 700, "end")
    text(30, 77, "Chavanne & Frangi   /   Eq. 2 replay   /   One input at a time, ±20% of its baseline", muted)
    text(30, 117, "Input", muted, 15, 700)
    text(292, 117, "Loss (d)", warm, 15, 700, "end")
    text(570, 117, "0", muted, 15, 700, "middle")
    text(930, 117, "Gain (d)", cool, 15, 700, "end")
    values = tornado(p)
    scale = 250 / max(max(loss, gain) for _, loss, gain in values)
    for i, (label, loss, gain) in enumerate(values):
        y = 150 + 41 * i
        tag("line", x1=30, x2=930, y1=y-21, y2=y-21, stroke="#dbe5e3")
        text(30, y+6, label)
        text(292, y+6, f"−{loss:.2f}", warm, 17, 700, "end")
        text(930, y+6, f"+{gain:.2f}", cool, 17, 700, "end")
        for left, length, color in [(570-loss*scale, loss*scale, warm), (570, gain*scale, cool)]:
            tag("rect", x=round(left, 3), y=y-10, width=round(length, 3), height=20, fill=color)
    tag("line", x1=570, x2=570, y1=129, y2=376, stroke=ink)
    text(30, 412, "Illustrative ranges only. Spans are sorted by total width. Effects cannot be added.", muted, 16)
    ET.indent(chart)
    return ET.tostring(chart, encoding="unicode") + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify outputs without writing")
    args = parser.parse_args()
    c, r, b = (load(key) for key in ("chavanne", "ragnoli", "boundary"))
    outputs = {CASES / "cases.csv": csv_text(rows(c, r, b)),
               DOCS / "tornado_sensitivity.svg": draw(c["eq2"])}
    for path, content in outputs.items():
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                raise SystemExit(f"Stale {path.name}. Run python docs/literature.py")
        else:
            path.write_text(content, encoding="utf-8", newline="\n")
    print(json.dumps({"chavanne": chavanne(c), "ragnoli": ragnoli(r),
                      "boundary": {"radio_v": b["branch"]["radio_v"],
                                   "other_system_days": b["battery"]["discharge_h"] / 24}},
                     indent=2))


if __name__ == "__main__":
    main()
