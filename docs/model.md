# Model, units and validation

Use [soil.json](../examples/soil.json) for DC-DC or branch data, [tracker.json](../examples/tracker.json) for battery measurements and [cold.json](../examples/cold.json) for an LDO. JSON and YAML share one schema. Use decimal fractions, e.g. 0.02 for 2%. All state currents are total currents in their stated scope, with no overlap. Unused states have zero duration. Supply finite numbers without unit suffixes. Unknown and duplicate fields are rejected.

## Cycle and current

`name` and `boundary` identify the profile. `temperature_c` is optional metadata. The `load` object uses `period_s`, `sleep_ma` and one pair of `*_ma` and `*_ms` for each of `sense`, `tx` and `rx`. Combine MCU work with the appropriate state. A cycle has at most one initial uplink and its retries. The model assumes identical current across attempts.

The nominal budget takes one scheduled TX and RX at face value, then fills the remaining time with sleep. It divides nominal mAh by mean mA and by 8,766 hours per year. It ignores missing branches, conversion, capacity derating, self-discharge, voltage limits and additional radio activity. It is a deliberately simple reference and can underestimate life if voltage conversion reduces input current.

For the adjusted and adverse schedules let `c` be `radio.confirmed_fraction`, `p` the conditional probability `retry_probability` of no ACK on each independent attempt and `r` the integer `max_retries` (0 to 100). Unconfirmed frames are sent once. Set `c` to zero internally if TX duration is zero.

```text
N = 1 + c × (p + p² + ... + pʳ)
A = c × (1 − p^(r+1))
TX ms = N × tx_ms × adr_airtime_factor
RX ms = N × rx_ms + A × ack_ms
sleep ms = 1000 × period_s − sense_ms − TX ms − RX ms
```

`N` is the expected attempt count for a scheduled uplink. `A` counts successful ACKs per cycle. `rx_ms` covers both receive windows as an aggregate per attempt. `ack_ms` is incremental time at the RX current. Set it to zero if already included. Set `adr_airtime_factor` to one for an observed TX duration. A measured schedule that already includes retries must disable retry modeling. The worst reachable attempt sequence must fit, even if the expected one fits. No queue, backoff costs, gateway model or regional compliance check is implied.

For each occupied state, calculate input mA before averaging. The peak is the greatest input current among occupied states.

| Scope or converter | Calculation |
|---|---|
| `battery_input` | Use the reported current directly. Omit `converter` and `other_ma`. |
| `converter_output` | Use the reported current as rail load. Omit `other_ma`. |
| `mcu_rf` and `datasheet` | Add the required `other_ma` to every reported state. This rail-side offset can be zero. For switched sensor loads, build a whole-rail state profile instead. |
| `converter.kind = dcdc` | `input_ma = rail_ma × output_v / (nominal_v × efficiency) + iq_ua / 1000` |
| `converter.kind = ldo` | `input_ma = rail_ma + iq_ua / 1000`. Include dropout in the battery-side cutoff. |

DC-DC efficiency is piecewise linear. `light_efficiency` anchors zero mA. `curve` is an increasing list of `[rail_ma, efficiency]` knots, held constant beyond the last knot. Efficiencies lie in (0, 1]. Supply efficiencies excluding separate quiescent draw, or set `iq_ua` to zero when it is already included. `nominal_v` stays fixed in the conversion step.

## Battery, voltage and end of life

All battery terms refer to the **pack at the stated temperature**. Enter measured effective resistance for the pulse duration. Adjust the capacity and resistance yourself when changing temperature. The useful charge window assumes a full start. `usable_fraction` derates nominal capacity independently of the explicit voltage cutoff. Avoid applying the same loss twice.

```text
Q0 = capacity_mah × usable_fraction
sag_v = peak_ma × resistance_ohm / 1000
f = clamp((cutoff_v + sag_v − empty_v) / (full_v − empty_v), 0, 1)
Qstop = f × Q0
a = 8766 × mean_input_ma
k = −ln(1 − self_discharge_per_year)
dQ/dyear = −a − kQ
t = ln(1 + k × (Q0 − Qstop) / (a + k × Qstop)) / k
```

`full_v` and `empty_v` anchor a linear open-circuit voltage curve. `cutoff_v` is the minimum loaded input voltage for service. `f = 1` gives immediate cutoff, even at full charge. For `k = 0` use `(Q0 − Qstop) / a`. Without load a nonzero threshold can still be reached by self-discharge. If no finite endpoint exists, `years` is JSON `null` and the EOL label is `unbounded`. Battery recovery, variable internal resistance, inrush, changing converter input voltage, harvester input and calendar aging beyond the specified factors are outside the model.

## Scenario ranges and interpretation

Each optional `ranges` entry is a dotted key with `[favorable, adverse]` values in **lifetime order** bracketing the baseline, e.g. `"converter.light_efficiency": [0.75, 0.30]`. Eligible parameters include all numeric load and radio fields, `other_ma`, converter `iq_ua` and `light_efficiency`, and battery capacity, usable fraction, cutoff, resistance and annual self-discharge. Use only keys present in the profile. Endpoints are validated separately, and the combined adverse profile must be feasible for `estimate`.

- `adjusted` uses the supplied baseline. `adverse` combines all adverse endpoints. Without ranges, both coincide and a warning is returned. `interval_years` lists adverse then adjusted life.
- `sensitivity` reports a fixed-order walk from ideal to adjusted. Each change depends on the preceding steps. Finite changes telescope to the adjusted minus ideal lifetime. With ranges, an additional tornado table shows uncertainty in individual inputs. Each tornado row perturbs a single parameter while holding all others at baseline. The rank uses favorable minus adverse lifetime. Loss and gain are relative to baseline. Unbounded differences are omitted as `null`. Spans depend on the chosen endpoints and do not partition the ideal-to-adjusted gap.

## Hand check

The soil example has 899.4 s of nominal sleep per cycle. The current integral is `12 × 0.2 + 48 × 0.24 + 11 × 0.16 + 0.01 × 899.4 = 24.674 mA·s`. Divide by 900 s for 0.0274156 mA, giving `2400 / (0.0274156 × 8766) ≈ 9.99` years. The adjusted schedule has `1 + 0.2 × (0.15 + 0.15²) = 1.0345` attempts. The tests also substitute lifetime into the charge equation and check each state's power balance.
