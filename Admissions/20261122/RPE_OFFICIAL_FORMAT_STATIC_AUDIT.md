# RPE 与官方格式静态审计（Static Audit）

范围：只读审计，未修改任何代码或谱面。禁止访问云端、iCloud 与同步文件（`*.icloud` 占位文件已排除）。

## 1. 数据来源

| 类别 | 路径 | 数量 |
|---|---|---|
| RPE 样本 | `RPESupResearch/Exoplanetary Mirage全点划/output_dot_slash_fixed.json` | 1 个谱面 |
| 官方谱面 | `Assets/Tracks/*/Chart_{EZ,HD,IN,AT}.json` | 1068 个（formatVersion 3: 1039，formatVersion 1: 29） |
| 内部模型 | `chart.py`、`judge_line.py`、`note.py`、`block_area.py` | 代码阅读 |

注意：RPE 结论基于单个样本，只能说明“该样本中出现的字段与取值”，不能推广为 RPE 全部格式。

## 2. RPE 样本结构（实测）

- 顶层键：`BPMList`、`META`、`chartTime`、`judgeLineGroup`、`judgeLineList`、`multiLineString`、`multiScale`。
- `META`：`RPEVersion=160`，`offset=0`，`duration=178.781998`，`song`/`background` 为文件名，含 `name`、`charter`、`composer`、`level`、`id`、`illustration`。
- `BPMList`：1 段，`{bpm: 192.0, startTime: [0, 0, 1]}`。
- `judgeLineList`：47 条判定线，`father` 全部为 -1，`bpmfactor` 全部为 1.0，`zOrder` 等字段齐全。
- 判定线控制器：`alphaControl`、`posControl`、`sizeControl`、`skewControl`、`yControl`，每条线 94 个控制点（计数来自 47 条线 × 2 的键统计），键为 `x` 加对应值与 `easing`。
- 判定线 `extended` 仅含 `inclineEvents`（47 条线）。
- 判定线 `eventLayers`：每条线 1 层，层内键为 `alphaEvents`、`moveXEvents`、`moveYEvents`、`rotateEvents`、`speedEvents`。
- 事件计数：alphaEvents 19988，moveXEvents 91680，moveYEvents 91680，rotateEvents 54495，speedEvents 1127。
- 事件键集合：`bezier`、`bezierPoints`、`easingLeft`、`easingRight`、`easingType`、`end`、`endTime`、`linkgroup`、`start`、`startTime`。
- `easingType`：除 `speedEvents` 外为 1（线性），共 257843 条；`speedEvents` 的 `easingType` 缺失（1127 条）。
- 事件时间：`end < start` 的事件为 0 条。

### 2.1 音符

- 判定线中有 `notes` 键的线为 32 条，其余 15 条无 `notes` 键（纯动画线，索引 24 起连续）。
- 音符总数 3440，`isFake` 全部为 0。
- 音符类型分布：`{1: 1152, 2: 211, 3: 1539, 4: 538}`。
- `above` 分布：`{1: 3280, 2: 160}`。
- 音符键集合（全部音符一致）：`above`、`alpha`、`endTime`、`isFake`、`positionX`、`size`、`speed`、`startTime`、`type`、`visibleTime`、`yOffset`。
- 取值：`alpha` 全为 255，`size` 全为 1.0，`speed` 全为 1.0，`yOffset` 全为 0.0，`visibleTime` 全为 999999.0。
- `positionX` 范围：-645.072 到 602.038，中位数 0.0。
- 音符起始拍（`startTime` 三元组 `[b, n, d]` 换算为 `b + n/d`）：40.0 到 547.5 拍，对应 12.5 s 到 171.094 s（按 192 BPM）。
- 分母集合：{1, 2, 4, 8, 16, 32}。

### 2.2 异常：type 3 音符时长为零

- type 3 共 1539 个音符，`endTime - startTime` 在拍单位下全部为 0（最小、最大、中位数均为 0，负时长 0 个）。
- 类型 3 在 RPE 规范中通常对应长按（hold），零时长与此冲突。
- 样本文件名含 `fixed`，疑为转换工具输出，需要先确认生成来源，再决定类型映射。这一点未能仅凭样本证实。

## 3. 官方格式（实测）

- formatVersion 3 和 1 两种，统计 1068 个谱面。
- 判定线键：`bpm`、`notesAbove`、`notesBelow`、`speedEvents`、`judgeLineMoveEvents`、`judgeLineRotateEvents`、`judgeLineDisappearEvents`。
- 音符键（样例）：`type`、`time`、`positionX`、`holdTime`、`speed`、`floorPosition`。
- 时间单位：`time` 为 1/32 拍，换算 `seconds = time × 1.875 / bpm`（与 `judge_line.py` 的 `seconds(t)` 一致，即 1 拍 = 32 单位）。
- `positionX` 范围（全部官方音符，689738 个）：-405.0 到 405.0，中位数 0.0。
- 事件键：`startTime`、`endTime`、`start`、`end`（速度事件另有 `value`）。

## 4. 字段对应关系

| 语义 | RPE | 官方 | 换算 / 状态 |
|---|---|---|---|
| 时间 | `[b, n, d]` 拍 | `time` 单位 1/32 拍 | 拍 = b + n/d；官方 ticks = 拍 × 32；秒 = 拍 × 60 / bpm。已与 `judge_line.py` 公式核对。 |
| BPM | `BPMList` 段，`[start_b, n, d]` | 每线 `bpm` | RPE 为全局段表，官方为每线值。样本仅 1 段，变速 BPM 未验证。 |
| 音符类型 | 1 tap, 2 drag, 3 hold, 4 flick（RPE 通用约定） | 1 tap, 2 hold, 3 flick, 4 drag（Phigros 约定） | **未经样本验证**。两套编号差异明确，需要有已知 hold 的 RPE 样本确认。 |
| 位置 | `positionX`（范围约 ±645） | `positionX`（范围 ±405） | 两者量级不同，缩放系数**未确认**。Step 1 审计中的 `positionX × 72 像素` 假设在本样本中无法验证。 |
| 按上下 | `above` 1/2 | `notesAbove` / `notesBelow` | 直接映射。 |
| 时长 | `endTime - startTime` | `holdTime`（ticks 或秒，待确认） | 样本中 type 3 时长为零，映射前需确认。 |
| 速度 | `note.speed`（全 1.0） 与 `speedEvents`（start/end） | `speed`；`speedEvents`（`value`） | 键名不同（`start`/`end` vs `value`），需要转换。 |
| 透明度 | `alpha`（0–255） | `alphaEvents`/判定线 opacity（0–255） | 单位一致，映射可行。 |
| 位移 | `moveXEvents`/`moveYEvents`（start 范围 -1350 到 2025） | `judgeLineMoveEvents`（编码值，如 440260） | 官方为编码值，RPE 为原始值，映射规则需要另行推导。 |
| 旋转 | `rotateEvents`（-720 到 660，度） | `judgeLineRotateEvents`（度） | 单位一致（均为度），样本支持直接映射。 |
| 判定线层级 | `father`（全 -1） | 无 | 样本无父子关系；存在时无法在官方模型中表达。 |
| 消失 | 无直接对应 | `judgeLineDisappearEvents` | 映射规则未知。 |

## 5. 无法实现或当前不支持的部分

以下项目在现有内部模型（`chart.py`、`judge_line.py`、`note.py`、`block_area.py`）中没有对应概念，或无法无损映射：

1. 音符 `size`、`yOffset`、`visibleTime`：官方格式无对应字段，样本中均为默认值，但不同谱面可能非默认。
2. 音符 `isFake`：官方无对应字段，样本中全为 0，无法表达假音符。
3. 音符 `alpha`（单音符透明度）：官方无对应字段。
4. 控制器 `sizeControl`、`skewControl`、`yControl`、`posControl`、`alphaControl`：官方无对应事件。`skewControl` 与 `yControl` 完全无映射。
5. `extended.inclineEvents`：官方无对应。
6. 多事件层 `eventLayers`：样本仅 1 层，但格式允许多层；内部模型只读单层，合并规则未定义。
7. 贝塞尔曲线（`bezier`、`bezierPoints`）与 `easingLeft`/`easingRight`：样本中 `easingType` 基本为 1（线性），但缓动曲线的内部实现未在本审计中核对，需要进一步确认是否可映射。
8. 判定线父子关系（`father`）：官方无层级概念。
9. `bpmfactor`（样本全 1.0）：映射未定义。
10. 变速 BPM 段表（`BPMList` 多段）：官方为每线 bpm，多段时间映射需要单独设计。
11. 动画线（无 `notes` 键的 15 条线）：可映射为无音符的判定线，但需要确认官方 `judgeLineDisappearEvents` 与 RPE 的显隐语义是否等价。
12. `multiLineString`、`multiScale`、`judgeLineGroup`、`numOfNotes`：纯视觉或冗余信息，不影响判定，无需映射。
13. 音符类型 3 的零时长问题（见 2.2）：在确认来源前，无法判断是数据错误还是类型映射错误。

## 6. 对 Step 1 审计的修正

- Step 1 中“单位为 1/32 拍”与本样本一致（RPE 为拍三元组，官方为 1/32 拍 tick），但 RPE 的拍换算需要通过 `b + n/d` 完成，不是 1/32 单位。
- Step 1 中“`positionX × 72` 像素”**未被本样本证实**，应标记为未验证。
- Step 1 中的 RPE 音符类型编号仍未验证，需要有 hold 音符的样本确认。
- Step 1 中“RPE 为拍三元组”得到确认。

## 7. 待办（需要的后续证据）

1. 提供至少一个包含真实长按（非零时长）的 RPE 样本，确认 type 3 的语义。
2. 确认 `output_dot_slash_fixed.json` 的生成工具与版本，判断零时长是否为转换结果。
3. 提供同一首曲目的官方谱面与 RPE 谱面，做逐音符对齐，验证位置缩放系数。
4. 确认官方 `holdTime` 的单位（ticks 还是秒）。

## 8. 状态

- Step 1 审计报告：`Admissions/20261122/RPE_SUPPORT_STEP1_AUDIT.md`（存在）。
- 算法替换报告：`Admissions/20261122/Algo3_Replacement_Report.md`（存在，已核对）。
- 本报告：`Admissions/20261122/RPE_OFFICIAL_FORMAT_STATIC_AUDIT.md`。
