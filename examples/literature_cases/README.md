# Three paper-based audits · 公开文献复算

The inputs here are published parameters. The replay uses the equations below and keeps author-reported numbers separate. We collected no hardware measurements. Each row illustrates a comparison limit. Missing metadata in this extract does not establish that the original paper omitted it.

三行分别展示理论与运行时长之差、周期分配冲突、跨硬件测点差异。资料来自四篇公开论文。C1–C9 只评价示例填入的字段，不能据此给原论文打分。第三行刻意对照两套系统，不能作为同原型配对。

From the repository root, run

```sh
python docs/literature.py --check
iot-batt-audit audit-batch examples/literature_cases/cases.csv -f html -o papers.html
```

Expect exit **1** on the second command. All three rows need review. Open the report locally for details. The [batch CSV](cases.csv) and [sensitivity chart](../../docs/tornado_sensitivity.svg) are generated from these three JSON inputs by [literature.py](../../docs/literature.py). Omit `--check` to rebuild both. The source JSON files are specific to the replay script. Use the CSV for the CLI.

## 1 · What separates 450 d from 220 d?

[Chavanne & Frangi, Smart networks of autonomous in-situ soil sensors](https://doi.org/10.1080/19648189.2022.2135026) · [public author manuscript](https://www.researchgate.net/publication/364423441_Smart_networks_of_autonomous_in-situ_soil_sensors) · [inputs](chavanne.json)

Use manuscript pp. 12–13, Eqs. 1–3, and the alkaline-pack discussion near Figs. 10–11. The 11 Wh assumption, 0.125 mW self-discharge and SF9 airtime of 0.4 s go with six points per hour. We keep the rounded 2 mJ processor term printed in the substitution after Eq. 2. The preceding state description gives 1.8 mJ.

| Quantity | Calculation | Result |
|---|---|---:|
| Energy per sample | 2 + 430 + 170 × 0.4 + 8 | 508 mJ |
| Eq. 2 average power | 0.035 + 0.125 + 6 × 508 / 3600 | 1.006667 mW |
| Eq. 3 average power | 0.035 + 0.125 + 0.015 + 0.71 + 0.285 × 0.4 | 0.999 mW |
| Eq. 2 and Eq. 3 lifetime | 11 / (0.024 × power in mW) | 455.30 d and 458.79 d |
| Reported theory minus reported operation | 450 − 220 | 230 d |

The last row is a descriptive difference. Table 4 and Figs. 10–11 motivate checking pack history, data rate, retries, last successful service and replacement cause. A voltage trace alone cannot establish the current measurement point or the service failure time. The replay does not assign the gap to any single cause.

The [interactive page](../../docs/demo_interactive.html) and SVG vary six Eq. 2 inputs by ±20% around the chosen values, one at a time. Durations are ranked by the span between the two endpoints. The range is our illustrative choice. It has no statistical coverage and does not come from the paper. A fractional hourly rate represents a long-run average.

## 2 · Which sleep interval fills the hour?

[Ragnoli et al., LoRa-Based Wireless Sensors Network for Rockfall and Landslide Monitoring](https://doi.org/10.3390/jlpea12030047) · §3.1, Fig. 8, Eqs. 1–2 and adjacent prose · [inputs](ragnoli.json)

The hourly successful-cycle calculation uses 15 s active at 35.7 mA and sleep at 16 µA. Keep 24 cycles per day and convert µA to mA before multiplying. The Fig. 8 retry trace is a different operating condition.

```text
daily mAh = 24 × (35.7 × 15 + 0.016 × sleep_seconds) / 3600
```

| Location | Sleep | Accounted per hour | Unallocated | Daily charge |
|---|---:|---:|---:|---:|
| Cycle description | 3585 s | 3600 s | 0 s | 3.9524 mAh |
| Sentence before Eq. 2 | 45 s | 60 s | 3540 s | 3.5748 mAh |

The paper gives about **3.56 mAh/day**. Multiplying its rounded per-state charges (0.148 and 0.0002 mAh) by 24 gives 3.5568 mAh/day. This arithmetic can explain rounding proximity but leaves the hour incomplete. The second result totals only the listed intervals. No demand is imputed to the gap. We flag C3 explicitly and keep the solar-assisted field voltage outside this darkness budget.

## 3 · What did the ammeter include?

[Boundary inputs](boundary.json) compare two distinct designs.

| Probe position | Public setup | Interpretation |
|---|---|---|
| [Sanchez-Vital et al., Energy Performance of LR-FHSS](https://doi.org/10.3390/s24175770), §§4.1–4.2, Fig. 5, Table 4 | Radio input at 3.3 V and +14 dBm TX. The Nucleo uses its own 5 V USB feed. | `rf_only` excludes the separately powered board. |
| [Sánchez-Sutil & Cano-Ortega, Smart Control and Energy Efficiency in Irrigation Systems Using LoRaWAN](https://doi.org/10.3390/s21217041), §4.5, Fig. 22a–b | Full discharge without a solar panel over 166.5 h (6.9375 d). | `battery_input` identifies the battery current channel. The regulator output in Fig. 22c–d is a separate point. |

Do not divide one study’s battery capacity by the other’s radio current or infer a common failure threshold. The CSV deliberately records the mismatch and withholds both error metrics. The observed discharge duration has no matching service log here.
