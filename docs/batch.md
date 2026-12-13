# CSV batch audit · 批量核查

Use the [complete synthetic file](../examples/batch.csv) as a template and the [paper cases](../examples/literature_cases/cases.csv) for incomplete reporting. The same [nine categories and point-error rules](checklist.md) apply to every row. The CLI reads local files only.

```sh
iot-batt-audit audit-batch examples/batch.csv
iot-batt-audit audit-batch examples/batch.csv -f json -o devices.json
iot-batt-audit audit-batch examples/literature_cases/cases.csv -f html -o papers.html
```

| Code | Meaning | 如何处理 |
|---:|---|---|
| 0 | Report complete, every row comparable | 所有行符合元数据门槛，仍需核对原始证据 |
| 1 | Report complete, at least one blocked row | 打开报告逐项核查，文献样例预期返回 1 |
| 2 | CLI, input or I/O error | 先修正命令或数据，格式错误时不写出部分报告 |

This exit policy applies to `audit-batch`. A valid `audit-pair` input still returns 0 even when a point error is withheld. In automation, handle 1 before treating a nonzero code as a failed command.

## Format

Use a comma-separated UTF-8 file (BOM optional). Quote fields containing commas, double quotes or newlines as in standard CSV. The header is case-sensitive and whitespace is stripped around values. Each row represents **one proposed comparison**. A single-sided record is allowed and will be marked incomplete.

```csv
name,prediction.days,observation.days,observation.status,conflict.C3,note
A,450,220,unknown,,Reported durations only
B,180,150,right_censored,"Workload changed, verify logs",Still sending
```

- Include a unique nonempty `name` and at least one header of the form `prediction.FIELD` or `observation.FIELD`. Expand the [checklist](checklist.md) field names with these prefixes. Columns may be omitted when reporting is incomplete. Unknown and duplicate headers, inconsistent row widths and repeated names are errors. Empty physical lines after the header are ignored.
- Enter durations as `prediction.years` or `prediction.days` and likewise for observations. Only one unit per side can be populated in each row. The output uses 365.25 days per year. Enter numbers without unit suffixes, use a decimal point, and supply counts as unsigned integers. Devices, cells and runs must each be at least one. Transactions may be zero.
- Use `true` or `false` for `prediction.independent_test`. Use `failed`, `right_censored` or `unknown` for `observation.status`. Only `failed` can pass the endpoint gate. Unknown status or any other unconfirmed description withholds point error. Empty cells and placeholders such as `NR`, `?` and `N/A` indicate missing evidence.
- Valid audit boundaries are `battery_input`, `converter_output`, `mcu_rf`, `rf_only` and `datasheet`. Only the first can pass. Use `rf_only` for an isolated radio feed. This audit label cannot be used as an estimation profile.
- Optional `doi` and `note` retain provenance and context in the report. To mark a contradiction, describe it in `conflict.C1` through `conflict.C9`. **Any nonblank conflict description blocks the row**, even when all fields are present. Leave resolved columns blank. The tool does not read papers, extract contradictions from prose or check DOIs online.

## Read a report

`summary` counts rows, comparable pairs, blocked pairs and right-censored observations. Each row counts once, even if two predictions use the same run. The counts do not estimate independent physical trials. `coverage` counts complete (R), partial (P) and unreported (NR) metadata by category. Every category sums to the row count. `conflicts` groups blocking reasons by category and reports how many rows each affects. The counts can overlap.

`records` follows input order with per-row coverage, missing fields, conflicts, mismatches and error metrics. Both error values are null for blocked rows. `observed_is_lower_bound` flags ongoing observations. A completed batch can mix valid errors and withheld errors. Markdown is the default. All three formats contain the summary, reasons and row details.

## 中文速查

每行写一组待比较记录，以唯一的 `name` 区分。用 `prediction.` 和 `observation.` 加上[九项表](checklist.md)中的字段名。单侧记录也能跑。时长同侧二选一填 `days` 或 `years`，数字无需单位，缺项留空。例中的 `conflict.C3` 由复核者填写，工具不会自动阅读论文。已解决的冲突列请清空。

汇总按记录数计，复用一次实测的多条预测也会分行统计。R 只表示字段齐全，同一行可能因测点、工况和终点同时受阻。按原因统计的行数不能直接相加。读到退出码 1 时，报告已生成，可逐行检查缺项与冲突。
