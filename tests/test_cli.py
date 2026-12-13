import json
import os
import subprocess
import sys

import pytest

from conftest import EXAMPLES
from iot_batt_audit.cli import main, read


def cli(*args):
    env = os.environ.copy()
    env.update(PYTHONPATH=os.pathsep.join([str(EXAMPLES.parent / "src"), env.get("PYTHONPATH", "")]),
               PYTHONUTF8="1")
    return subprocess.run([sys.executable, "-B", "-m", "iot_batt_audit", *args],
                          capture_output=True, encoding="utf-8", env=env, timeout=15)


@pytest.mark.parametrize("command,source,expected", [
    ("estimate", "cold.json", "interval_years"), ("sensitivity", "soil.json", "tornado"),
    ("audit-pair", "pair.json", "signed_error_pct"), ("demo", None, "adjusted")
])
def test_end_to_end(command, source, expected):
    args = [command, "--format", "json"]
    if source:
        args.append(EXAMPLES / source)
    res = cli(*args)
    assert res.returncode == 0, res.stderr
    report = json.loads(res.stdout)
    if source:
        assert expected in report
    else:
        assert len(report) == 3 and all(expected in r for r in report)


@pytest.mark.parametrize("command,filename,expected", [
    ("estimate", "soil.json", "Adjusted state"),
    ("audit-pair", "pair.json", "Fit and test provenance"),
    ("sensitivity", "cold.json", "battery.resistance_ohm"),
])
@pytest.mark.parametrize("fmt", ["md", "html"])
def test_reports(tmp_path, command, filename, expected, fmt):
    path = tmp_path / f"report.{fmt}"
    assert main([command, str(EXAMPLES / filename), "-o", str(path), "-f", fmt]) == 0
    content = path.read_text(encoding="utf-8")
    assert expected in content
    if fmt == "html":
        assert "<table>" in content and "https://" not in content
        if command == "sensitivity":
            assert 'class="loss"' in content
    else:
        assert content.startswith("# IoT") and "|---|" in content


def test_censor_batch_html_escaping(pair, tmp_path, capsys):
    pair["name"] = "<script>stop()</script> | 注释"
    pair["observation"]["status"] = "right_censored"
    path = tmp_path / "cases.json"
    path.write_text(json.dumps([pair, pair]), encoding="utf8")
    main(["audit-pair", str(path), "-f", "html"])
    html = capsys.readouterr().out
    assert html.count("Point error withheld") == 2
    assert "at least 1" in html and "<script>" not in html and "&lt;script&gt;" in html
    main(["audit-pair", str(path), "-f", "json"])
    assert all(r["signed_error_pct"] is None for r in json.loads(capsys.readouterr().out))


def test_yaml_and_json_equivalence(soil, tmp_path):
    import yaml
    path = tmp_path / "soil.yaml"
    path.write_text(yaml.safe_dump(soil), encoding="utf8")
    res = cli("estimate", path, "-f", "json")
    assert res.returncode == 0, res.stderr
    assert read(path) == soil
    assert json.loads(res.stdout)["name"] == soil["name"]


@pytest.mark.parametrize("filename,data", [
    ("bad.yaml", "name: node\nname: duplicate"), ("bad.json", '{"a":1,"a":2}'),
    ("bad.json", "[]"), ("bad.json", "{broken"),
    ("bad.yaml", "!!python/object:object {}"), ("bad.yaml", "key: [")
])
def test_bad_data_no_traceback(tmp_path, filename, data):
    path = tmp_path / filename
    path.write_text(data, encoding="utf8")
    res = cli("estimate", path)
    assert res.returncode == 2
    assert "error:" in res.stderr and "Traceback" not in res.stderr


def test_blocked_yaml_example():
    res = cli("audit-pair", EXAMPLES / "blocked.yaml", "-f", "json")
    assert res.returncode == 0, res.stderr
    report = json.loads(res.stdout)
    assert report["signed_error_pct"] is None
    assert report["mismatches"] == [
        {"field": "hardware", "prediction": "board-A", "observation": "board-B"}]
    assert {"right_censored", "hardware_mismatch", "prediction_branch_only",
            "missing_eol_threshold"} <= set(report["blockers"])


def test_no_input_overwrite(tmp_path):
    path = tmp_path / "node.json"
    path.write_text("{}", encoding="utf8")
    assert cli("estimate", path, "-o", path).returncode == 2
    assert path.read_text(encoding="utf8") == "{}"
