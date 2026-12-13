"""Build the README chart directly from the three public scenarios."""
import argparse
import json
from math import log10
from pathlib import Path
from xml.etree import ElementTree as ET

from iot_batt_audit import estimate

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "comparison.svg"
SERIES = ("ideal", "adjusted", "adverse")
COLORS = ("#225ca3", "#00705a", "#b84618")
NAMES = (("soil", "Soil probe", "15 min"),
         ("tracker", "Tracker", "30 s"),
         ("cold", "Cold node", "-20 °C"))


def draw():
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox="0 0 980 400",
                     role="img", attrib={"aria-labelledby": "title desc"})
    ET.SubElement(svg, "title", id="title").text = "Battery lifetime in days (log scale)"
    ET.SubElement(svg, "desc", id="desc").text = (
        "Synthetic model scenarios. Exact estimates rounded to one decimal day on the right.")

    def tag(kind, **attrs):
        return ET.SubElement(svg, kind, {k.replace("_", "-"): str(v) for k, v in attrs.items()})

    def text(x, y, label, size=16, anchor="start", bold=False, color="#17304a"):
        tag("text", x=x, y=y, fill=color, font_family="Arial, sans-serif",
            font_size=size, text_anchor=anchor, font_weight=700 if bold else 400).text = label

    def mark(i, x, y):
        color = COLORS[i]
        if i == 0:
            tag("circle", cx=x, cy=y, r=7, fill="white", stroke=color, stroke_width=3)
        elif i == 1:
            tag("rect", x=x - 7, y=y - 7, width=14, height=14, fill=color)
        else:
            tag("path", d=f"M{x} {y-9}l9 9 -9 9 -9 -9Z", fill=color)

    def xof(days):
        if not 8 <= days <= 5000:
            raise ValueError("update plot domain for changed scenario")
        return round(162 + 466 * log10(days / 8) / log10(5000 / 8), 2)

    tag("rect", width=980, height=400, fill="#ffffff")
    text(22, 40, "Battery lifetime", 27, bold=True)
    text(247, 40, "Days  /  logarithmic scale", 18, color="#46627a")
    for i, key in enumerate(SERIES):
        x = 706 + 106 * i
        mark(i, x, 34)
        text(x, 72, key.capitalize(), 17, "middle", True, COLORS[i])
    for tick in (10, 30, 100, 300, 1000, 3000):
        x = xof(tick)
        tag("line", x1=x, x2=x, y1=86, y2=334, stroke="#d4dfe8", stroke_width=1)
        text(x, 72, str(tick), 15, "middle", color="#46627a")
    for j, (name, label, note) in enumerate(NAMES):
        y = 126 + j * 83
        tag("line", x1=20, y1=y - 41, x2=960, y2=y - 41, stroke="#d4dfe8")
        text(22, y - 2, label, 18, bold=True)
        text(22, y + 20, note, 16, color="#46627a")
        profile = json.loads((ROOT / "examples" / f"{name}.json").read_text(encoding="utf8"))
        result = estimate(profile)
        days = [result[key]["years"] * 365.25 for key in SERIES]
        tag("line", x1=xof(min(days)), x2=xof(max(days)), y1=y, y2=y,
            stroke="#93a6b5", stroke_width=3)
        for i, n in enumerate(days):
            mark(i, xof(n), y)
            text(706 + 106 * i, y + 7, f"{n:,.1f}", 19, "middle", True, COLORS[i])
    tag("line", x1=20, y1=334, x2=960, y2=334, stroke="#d4dfe8")
    text(22, 372, "Synthetic inputs   /   Model outputs only   /   Each adverse case combines its stress settings.",
         17, color="#46627a")
    ET.indent(svg)
    return ET.tostring(svg, encoding="unicode") + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    content = draw()
    if args.check:
        if OUTPUT.read_text(encoding="utf8") != content:
            raise SystemExit("Chart is stale. Run python docs/chart.py")
    else:
        OUTPUT.write_text(content, encoding="utf8")
