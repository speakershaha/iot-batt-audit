"""Audit IoT battery lifetime, sensitivity and prediction versus field data."""
import argparse
import json
from pathlib import Path
import sys

from . import __version__
from .batch import audit_batch
from .model import estimate, sensitivity
from .pairs import audit_pair
from .reports import render


def _unique(items):
    result = {}
    for key, val in items:
        if not isinstance(key, str) or key in result:
            raise ValueError(f"non-string or duplicate key: {key!r}")
        result[key] = val
    return result


def _yaml(text):
    try:
        import yaml
    except ImportError as exc:
        raise ValueError("YAML needs pip install 'iot-batt-audit[yaml]'") from exc

    class Loader(yaml.SafeLoader):
        def construct_mapping(self, node, deep=False):
            return _unique(self.construct_pairs(node, deep=deep))

    try:
        return yaml.load(text, Loader=Loader)
    except yaml.YAMLError as exc:
        raise ValueError(f"invalid YAML: {exc}") from exc


def read(path):
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() in (".yaml", ".yml"):
        return _yaml(text)
    return json.loads(text, object_pairs_hook=_unique)


def _demo():
    directory = Path(__file__).resolve().parent / "profiles"
    if not (directory / "soil.json").is_file():
        directory = directory.parents[2] / "examples"
    return [estimate(read(directory / f"{name}.json")) for name in ("soil", "tracker", "cold")]


def main(argv=None):
    parser = argparse.ArgumentParser(prog="iot-batt-audit", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, desc in (("estimate", "Compare ideal, adjusted and adverse lifetimes"),
                       ("sensitivity", "Explain budget changes and rank sensitivity ranges"),
                       ("audit-pair", "Check prediction vs field data (object or array)"),
                       ("audit-batch", "Check CSV rows (0 comparable, 1 blocked, 2 invalid)"),
                       ("demo", "Run three bundled synthetic scenarios")):
        cmd = commands.add_parser(name, help=desc)
        if name != "demo":
            source = "UTF-8 CSV" if name == "audit-batch" else "UTF-8 JSON or optional YAML"
            cmd.add_argument("input", type=Path, help=source)
        cmd.add_argument("-f", "--format", choices=["md", "html", "json"], default="md")
        cmd.add_argument("-o", "--output", type=Path, help="write a UTF-8 report")
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            result = _demo()
        else:
            if args.output and (args.input.resolve() == args.output.resolve() or
                                (args.output.exists() and args.input.samefile(args.output))):
                raise ValueError("input and output cannot be the same file")
            if args.command == "audit-batch":
                result = audit_batch(args.input)
            else:
                data = read(args.input)
                if args.command == "audit-pair" and isinstance(data, list):
                    if not data:
                        raise ValueError("empty list of pairs")
                    result = [audit_pair(pair) for pair in data]
                else:
                    fn = {"audit-pair": audit_pair, "estimate": estimate, "sensitivity": sensitivity}
                    result = fn[args.command](data)
        output = render(result, args.format)
        if args.output:
            args.output.write_text(output, encoding="utf-8")
        else:
            sys.stdout.write(output)
    except (OSError, ValueError, RecursionError) as exc:
        parser.error(str(exc))
    return int(args.command == "audit-batch" and result["summary"]["blocked"] > 0)
