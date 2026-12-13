# iot-batt-audit · v0.2.0

用 Python 复核 IoT 和 LoRaWAN 节点的电池寿命预算，判断现场记录能否与预测值直接比较。

[合成土壤探头](examples/soil.json)只按支路电流估算可用 **9.99 年**，补上整机开销和脉冲截止后为 **3.30 年**。这是同一组输入的模型复算，实际寿命仍需独立测量。

[English](README.md) · [离线互动演示](docs/demo_interactive.html) · [CSV 使用指南](docs/batch.md) · [模型与字段](docs/model.md) · [九项核查表](docs/checklist.md) · [MIT 许可](LICENSE) · [引用](CITATION.cff)

## 30 秒试跑

在仓库根目录用 Python 3.10+ 运行。首次安装耗时另计，JSON 示例运行时只用标准库。输出表格依次列出理想、校正和不利情景。

```sh
python -m pip install .
python -m iot_batt_audit estimate examples/soil.json
```

## 理论 450 天，现场运行 220 天，差在哪？

[Chavanne 与 Frangi](https://doi.org/10.1080/19648189.2022.2135026) 在论文中给出了这两个数字。按作者稿式 2 代入行复算约 **455.30 天**，按式 3 合并系数复算约 **458.79 天**。还要查电池批次、实际发包与重传、最后成功上报和更换原因。工具会保留原报值和复算结果，暂缓计算验证误差。

![离线复算式 2 得到 455.30 天。六个输入按寿命变化幅度排序。](docs/demo_interactive.png)

[下载灵敏度图 (SVG)](docs/tornado_sensitivity.svg)

下载并双击[离线演示页](docs/demo_interactive.html)，拖动六个滑块看排序变化，再用九项自查表检查自己的记录。图中 ±20% 是演示假设。[三组文献样例](examples/literature_cases/README.md)还包括每小时休眠 3585 秒与 45 秒的冲突，以及不同系统的电池端和射频支路对照。论文中的现场数据均归原作者，本项目未做硬件实测。

## 只测一条支路会差多少？

以[土壤探头](examples/soil.json)为例，只看 MCU 和射频支路，标称容量除以平均电流得到 **9.99 年**。补上漏测负载、转换损耗、无线开销、自放电和欠压截止后，结果为 **3.30 年**。把各项同时调到示例给定的不利端，结果为 **1.89 年**。

![三个合成场景的寿命对比，横轴为天数，采用对数刻度。空心圆表示理想值，方块表示校正值，菱形表示悲观值。](docs/comparison.svg)

图表由程序直接计算生成。输入是为演示机制设计的合成参数，不能当作现场实测数据。区间两端对应两套明确假设，不代表统计置信区间。

## 更多命令

需要 Python 3.10 或更新版本。读 JSON、计算和生成报告只用标准库。

```sh
iot-batt-audit --version
iot-batt-audit audit-batch examples/batch.csv -f json -o devices.json
iot-batt-audit demo
iot-batt-audit estimate examples/soil.json -f json
iot-batt-audit sensitivity examples/tracker.json -f html -o tracker.html
iot-batt-audit audit-pair examples/pair.json -f md -o pair.md
```

需要 YAML 时执行 `python -m pip install ".[yaml]"`，然后试试 `iot-batt-audit audit-pair examples/blocked.yaml`。五条命令均支持 `-f md|json|html` 和 `-o 文件名`，默认输出 Markdown。HTML 无需联网。也可用 `python -m iot_batt_audit` 启动。

### 一次检查多篇文献或多台设备

```sh
iot-batt-audit audit-batch examples/literature_cases/cases.csv -f html -o papers.html
```

文献示例预期 **返回 1 并生成完整报告**。打开 `papers.html` 看覆盖统计、冲突分类和逐行缺项。返回 0 表示全部通过，返回 2 表示命令、输入或文件读写出错。可从[两条完整合成记录](examples/batch.csv)开始替换。列名、天与年的换算、人工冲突标记详见 [CSV 指南](docs/batch.md)。

## 先选测流边界

| `boundary` | 分态电流的口径 | 程序补算的项目 |
|---|---|---|
| `battery_input` | 整机电池端 | 不重复加转换器损耗 |
| `converter_output` | 整条稳压输出电源轨 | DC-DC 效率曲线或 LDO 模型，加输入静态电流 |
| `mcu_rf` | MCU 与射频支路 | 先加漏测的恒定负载 `other_ma`，再折算到电池端 |
| `datasheet` | 根据规格书假设的输出侧电流 | 同支路算法，另标明缺乏整机实测证据 |

- **estimate** 给出理想、校正、悲观三种结果。[低温节点](examples/cold.json)演示了电池还有余量时，发射脉冲如何提前触发欠压。
- **sensitivity** 按单因素变化造成的寿命跨度排序，离线 HTML 附双向 Tornado 图。排序受输入范围影响，不能把各项跨度相加。
- **audit-pair** 核查 C1–C9。仍在工作的设备只记寿命下界。支路测流、硬件不符、缺少截止阈值、用同一批数据定参与测试等情况会阻止计算点误差。可输入配对数组批量检查。
- **demo** 直接运行随包安装的三组场景。

这是工程近似工具，无法模拟电化学过程。模型采用互不重叠的周期状态、固定有效内阻、线性开路电压曲线和代表性输入电压。温度只标记工况，应自行提供该温度下的容量与内阻。部署前仍需用独立测量验证。

## 复现与测试

```sh
python -m pip install ".[test]"
python -m pytest -q
python docs/chart.py --check
python docs/literature.py --check
node tests/demo.cjs
```

最后一条是可选的页面脚本测试，需要 Node.js 22+，无需安装 npm 包。用 `python docs/chart.py` 重绘合成场景图，用 `python docs/literature.py` 重建文献 CSV 和 Tornado 图。详见[更新记录](CHANGELOG.md)。[计算说明](docs/model.md)含手算校验，[配对示例](examples/pair.json)仅用于演示字段与逻辑。仓库不含论文原始数据。
