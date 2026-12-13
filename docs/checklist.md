# Pair audit • 配对核查

For CSV, use [audit-batch](batch.md). The same categories apply. The additional audit label `rf_only` marks an isolated radio measurement.

`audit-pair` takes one object or a nonempty array. Start with [the complete synthetic pair](../examples/pair.json) or [the censored example](../examples/blocked.yaml). Provide `name`, `prediction` and `observation`. Durations in `years` use 365.25 days. The audit consumes a reported prediction, which can come from `estimate` or another model. Copy the chosen scenario value and document its scope. A model-adjusted branch measurement still has branch provenance.

## Nine reporting categories

The columns identify required metadata for this strict comparison policy. All fields are text except years, °C and volts (numbers), counts (integers), and `independent_test` (boolean). Text may identify a trace or run record with a precise locator. The CLI does not fetch evidence.

| ID | Category | Prediction | Observation |
|---|---|---|---|
| C1 | Electrical boundary 供电点与电路 | `hardware`, `boundary`, `supply_path` | Same fields |
| C2 | Battery and start 电池与初态 | `battery`, `start_state`, `temperature_c`, `charging` | Same fields |
| C3 | Workload 应用负载与无线周期 | `workload`, `radio_mode` | Same fields |
| C4 | Electrical data 分时电流与电压 | Model inputs in C8 | `current_trace`, `voltage_trace`, `sampling`, `window` |
| C5 | Start and end event 观察起止与寿终 | `years`, `origin`, `function`, `eol_v` | Same fields plus `status`, `end_event`, `resolution` |
| C6 | Service logs 设备与发包日志 | — | `run_id`, `log_window`, `success_rule`, `log_ref` |
| C7 | Replication 重复与独立性 | — | `devices`, `cells`, `runs`, `transactions`, `reuse_order` |
| C8 | Recalculation 预测可复算性 | `inputs_ref`, `equation_ref`, `output_ref` | — |
| C9 | Fit and test provenance 拟合与测试来源 | `input_provenance`, `independent_test` | `test_provenance` |

Record connected supplies, included branches and instrument position under C1. Give cell chemistry, pack arrangement, nominal and usable capacities and starting charge under C2. Specify sensing, processing, payload, PHY, retries and actual traffic under C3. Include port, range, units, bandwidth and integration window under C4. For a failure, C5 should locate the last success, first failure, cause and timing precision. For an ongoing run, record the closure and last known service. C6 needs run-specific IDs and clock coverage. Count devices, cells and runs separately from packets in C7. C8 should link the state table, charging assumptions, units, calculation and result. C9 should identify each device, cell and trace used in parameter selection and testing.

## What the gate decides

`R` means all mapped fields were supplied, `P` means partial coverage, `NR` means none. Every category applies to this physical-run versus prediction schema, so `NA` never bypasses the gate. These labels measure field presence. They cannot certify the contents or replace human scoring.

- Both sides must identify `battery_input`. Match hardware, battery, start state, temperature, charging, workload, radio mode, time origin, function and EOL voltage. Use canonical text IDs. Numeric matching allows an absolute tolerance of 1e-9. Keep supply-path descriptions for manual review.
- A confirmed endpoint needs `observation.status = failed`, positive elapsed time and a positive declared EOL threshold on both sides. Use `right_censored` for a still-operating unit and `unknown` for unresolved closure. Only right censoring marks a lower bound.
- All nine categories must be complete. An independent test must be explicitly declared and input and test provenance identifiers must differ. Distinct IDs cannot prove independence. Check the underlying runs.
- Eligible pairs return `signed_error_pct = 100 × (prediction − observation) / observation` and its absolute value. A positive sign indicates overprediction. Otherwise both errors are `null`, with reasons and missing fields. This conservative gate for voltage-defined endpoints is a tool policy. Other study designs may require a different analysis.

## 中文使用提示

先固定一对同配置、同起点、同服务定义的预测与实测记录。每项的 R、P、NR 只表示字段填报程度。九类都适用于本工具所接受的配对设计，不能用 NA 跳过。请人工核对测点接线、日志覆盖、重复独立性和取参与测试数据是否重合。

`failed` 表示确认寿终，`right_censored` 表示观察结束时仍能提供服务，`unknown` 表示结束原因不明。右删失只给下界。工具要求明确电压阈值，单纯功能失效但未给电压阈值的记录也会保留原因并停止计算误差。正误差代表高估，分母是实测寿命。
