# iot-batt-audit · v0.2.0

Audit battery life estimates for IoT and LoRaWAN nodes and check whether field observations can be compared with predictions.

The [synthetic soil probe](examples/soil.json) goes from **9.99 years** on branch current alone to **3.30 years** after board losses and pulse cutoff. Both figures are model outputs. Field lifetime requires independent measurements.

[简体中文](README_CN.md) · [Offline demo](docs/demo_interactive.html) · [CSV guide](docs/batch.md) · [Equations and input guide](docs/model.md) · [Reporting checklist](docs/checklist.md) · [MIT](LICENSE) · [Cite](CITATION.cff)

## 30-second quick start

From the checkout, run the JSON example with Python 3.10+. Allow extra time for installation. JSON needs only the standard library at runtime. The output lists ideal, adjusted and adverse scenarios.

```sh
python -m pip install .
python -m iot_batt_audit estimate examples/soil.json
```

## Why did a 450-day estimate become a 220-day run?

[Chavanne & Frangi](https://doi.org/10.1080/19648189.2022.2135026) reported both figures. Replaying the printed coefficients gives **455.30 days** with Eq. 2 and **458.79 days** with Eq. 3. To interpret the remaining gap, first check the pack history, actual traffic and service endpoint. This tool withholds validation error when those checks are unresolved.

![Offline Eq. 2 replay with 455.30 days and six sensitivity controls.](docs/demo_interactive.png)

[Download the sensitivity chart (SVG)](docs/tornado_sensitivity.svg)

Open the downloaded [interactive HTML](docs/demo_interactive.html) locally to explore six assumptions and a nine-item self-check in Chinese. The page works offline. The ±20% ranges are illustrative. The [three public-paper cases](examples/literature_cases/README.md) also replay a disputed sleep interval and contrast an isolated radio feed with a battery measurement on a different system. All field figures come from the cited authors.

## How much of the board did you measure?

The [soil probe](examples/soil.json) looks good for **9.99 years** when the measured branch average is divided into nominal capacity. Accounting for the rest of the board, conversion, traffic, self-discharge and pulse cutoff gives **3.30 years**. Combining the adverse settings gives **1.89 years**. Change the assumptions and rerun the same calculation.

![Three simulated scenarios on a log scale in days. Soil 3647.6, 1203.8, 690.0. Tracker 71.4, 45.9, 18.8. Cold 2619.8, 293.4, 10.9.](docs/comparison.svg)

The three profiles in this second chart are synthetic engineering scenarios. The chart uses actual CLI model results. These scenarios supply neither field observations nor statistical confidence limits.

## More commands

Python 3.10+ · standard library for JSON and all reports · optional PyYAML

```sh
iot-batt-audit --version
iot-batt-audit audit-batch examples/batch.csv -f json -o devices.json
iot-batt-audit demo
iot-batt-audit estimate examples/soil.json -f json
iot-batt-audit sensitivity examples/tracker.json -f html -o tracker.html
iot-batt-audit audit-pair examples/pair.json -f md -o pair.md
```

For YAML, install with `python -m pip install ".[yaml]"` and try `iot-batt-audit audit-pair examples/blocked.yaml`. Every command accepts `-f md|json|html` and `-o FILE`. Markdown is the default. HTML works offline. `python -m iot_batt_audit` also works after installation.

### Audit multiple publications or devices

```sh
iot-batt-audit audit-batch examples/literature_cases/cases.csv -f html -o papers.html
```

**Expect exit 1 and a complete report** for the three paper cases. Open `papers.html` for coverage, conflicts and the evidence missing from each proposed comparison. Exit 0 means every row passed. Exit 2 indicates invalid input, arguments or an I/O error. Copy the [complete synthetic CSV](examples/batch.csv) for your own data. The [schema](docs/batch.md) explains duration units and reviewer flags.

## Pick the measurement point first

| `boundary` | What the state currents include | What the model adds |
|---|---|---|
| `battery_input` | All battery-side loads | No additional conversion loss |
| `converter_output` | Entire regulated rail | DC-DC curve or LDO, plus input quiescent current |
| `mcu_rf` | MCU and radio branch | Explicit `other_ma` at the rail, then conversion |
| `datasheet` | Assumed rail currents | Same accounting as a branch, with a provenance warning |

- **Estimate** compares a nominal single-attempt budget with adjusted and adverse cases. The [cold node](examples/cold.json) demonstrates how a TX pulse can trip the cutoff while charge remains.
- **Sensitivity** shows each change from ideal to adjusted in a fixed order. It separately ranks the span from each user-specified range, with a two-sided tornado plot in HTML. Check the range widths before interpreting the ranking.
- **Audit-pair** screens nine reporting categories. A right-censored run contributes a lower bound. Incomplete reporting, branch-only data, unconfirmed failure, mismatched hardware and reused calibration data suppress point errors. An array of pairs produces a batch report.
- **Demo** runs all three examples from installed package data.

This is a first-order engineering audit. It assumes repeated non-overlapping states, fixed effective resistance, a linear open-circuit voltage curve and a representative input voltage. Temperature labels the conditions for your parameters. It supplies no chemistry, weather, network or degradation simulation. Validate with independent traces before relying on a budget.

## Reproduce

```sh
python -m pip install ".[test]"
python -m pytest -q
python docs/chart.py --check
python docs/literature.py --check
node tests/demo.cjs
```

The optional demo check uses Node.js 22+ with no npm packages. Regenerate the synthetic chart with `python docs/chart.py` and the paper CSV and sensitivity SVG with `python docs/literature.py`. See the [changelog](CHANGELOG.md). The [model guide](docs/model.md) includes an independent arithmetic check. The [pair fixture](examples/pair.json) demonstrates schema behavior only. No research traces or private datasets are distributed.
