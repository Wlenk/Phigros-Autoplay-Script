# RPE Support V1 — Step 1 架构审计报告

日期: 2026-11-22
范围: PhiAPS 当前谱面加载与规划数据接口的只读审计
约束: 仅读取，未修改任何代码或谱面文件；未访问 iCloud / 云端同步文件（`*.icloud`、`Admissions/.notedeep/` 未读取内容）

---

## 1. 检查范围

| 模块 | 文件 |
|---|---|
| 官方谱面解析器 | [chart.py](chart.py), [judge_line.py](judge_line.py), [note.py](note.py) |
| 谱面加载入口 | [main.py](main.py#L451) (`Chart.from_dict(json.load(...))`) |
| 判定区域 | [block_area.py](block_area.py#L232) (`BlockAreas`) |
| 规划数据接口 | [algo/algo2.py](algo/algo2.py) (`SimpleNote`/`Frame`/`Frames`), [algo/algo3.py](algo/algo3.py#L435) (`solve`), [algo/algo3beta1.py](algo/algo3beta1.py#L623) (`solve`) |
| 输出类型 | [algo/algo_base.py](algo/algo_base.py) (`TouchEvent`) |
| 样本 | `Assets/Tracks/*/Chart_*.json`（1068 个有效官方谱面，不含 `.ans.json`） |

排除项: `extract.py` 为 Unity 资源提取器，与谱面解析无关，未纳入。

---

## 2. 现有内部数据结构

### 2.1 Chart（[chart.py](chart.py)）

- 字段: `version`, `offset`, `notes_count`, `judge_lines`, `block_areas`
- 分发逻辑: 仅依据 `d['formatVersion']`（[chart.py](chart.py#L22)），`version == 1` 走 `from_dict_v1`，其余全部走 `from_dict`（v3 路径）。
- `offset` 取自 `d['offset']`（[chart.py](chart.py#L15)），顶层必需。
- `notes_count` 缺省时由音符数求和（[chart.py](chart.py#L25)）。
- `block_areas` 取自 `d.get('blockAreaList', [])`（[chart.py](chart.py#L26)），属于非官方原生字段。

### 2.2 JudgeLine（[judge_line.py](judge_line.py)）

| 字段 | 类型 | 语义 |
|---|---|---|
| `bpm` | float | 单一常量 BPM，线级别 |
| `notes_above` / `notes_below` | list[Note] | 音符 |
| `speed_events` | list[SpeedEvent] | `startTime, endTime, floorPosition, value` |
| `disappear_events` | list[NormalEvent] | 透明度 |
| `move_events` | list[NormalEvent] | 位置，`start/end` 归一化，`start2/end2` 为 y |
| `rotate_events` | list[NormalEvent] | 角度（度） |

时间换算（[judge_line.py](judge_line.py#L103)）:

- `seconds(t) = t * 1.875 / bpm`
- `time(s) = s * bpm / 1.875`

即内部时间单位为 1/32 拍，且**整条判定线只能使用一个 bpm**。

位置换算（`pos`，[judge_line.py](judge_line.py)）: `x = e * 1280`，`y = 720 - e2 * 720`。

### 2.3 Note（[note.py](note.py)）

字段: `typ`（1 TAP / 2 DRAG / 3 HOLD / 4 FLICK）, `time`, `x`, `hold`, `speed`, `floor`。

- `width` 固定 48，`height` 固定 2，无尺寸倍率字段。
- 无 `isFake`、`alpha`、`yOffset`、`visibleTime`、`isCover` 等概念。

### 2.4 规划侧接口（algo2 / algo3 / algo3beta1 相同结构）

`solve(chart)` 的数据流（以 [algo/algo3.py](algo/algo3.py#L435) 为例）:

1. `Frames(chart.block_areas)`
2. 遍历 `chart.judge_lines` 与 `notes_above + notes_below`
3. `ms = round(line.seconds(note.time) * 1000)`
4. 位置由 `line.pos(note.time)` + `note.x * 72` 沿 `line.angle` 旋转得到
5. HOLD 展开为 1 个 TAP + 逐毫秒 DRAG（`line.time((ms+offset)/1000)`）
6. FLICK 提前 `flick_start = -50` ms 放入帧
7. 去重键 `(ms, typ, round(x,1), round(y,1))`
8. 输出 `dict[int, list[TouchEvent]]`，`TouchEvent(pos, action, pointer)`

`SimpleNote` 字段: `note_type, timestamp, pos, angle, line, note_id`。`Frame` 和 `Frames` 仅以毫秒时间戳为键，不感知谱面原始时间单位。

### 2.5 未被规划器使用的字段（基于 grep 结果）

- `Chart.offset`: 在 algo / main 中未检索到引用（仅 chart.py 赋值）。
- `JudgeLine.floor(t)`、`JudgeLine.opacity(t)`: 在 algo / main 中未检索到调用。
- `Note.speed`、`Note.floor`: 仅在 from_dict 中赋值，规划器未检索到读取。

注: 上述为 grep 检索结论，未运行时验证。

---

## 3. 官方格式实测（Assets 样本）

对 `Assets/Tracks/Credits.Frums.0/Chart_HD.json` 的只读结构检查:

- 顶层键: `formatVersion`, `offset`, `judgeLineList`
- 判定线键: `bpm`, `notesAbove`, `notesBelow`, `speedEvents`, `judgeLineMoveEvents`, `judgeLineRotateEvents`, `judgeLineDisappearEvents`
- 音符键: `type`, `time`, `positionX`, `holdTime`, `speed`, `floorPosition`
- 速度事件键: `startTime`, `endTime`, `value`（v1 样本中可缺 `floorPosition`）
- 移动事件键: `startTime`, `endTime`, `start`, `end`

全部 1068 个有效样本的分布（只读统计）:

| 项目 | 数量 |
|---|---|
| formatVersion = 3 | 1039 |
| formatVersion = 1 | 29 |
| 含 `numOfNotes` | 5 |
| 不含 `numOfNotes` | 1063 |
| 含 `blockAreaList` 非空 | 25 |
| 无 `blockAreaList` | 1043 |

工作区内未发现任何 RPE 相关代码、注释、样本或格式版本常量（已排除 venv、Assets、Admissions 与日志目录，检索关键词 `rpe`、`bpmList`、`judgeLineList`、`formatVersion`）。唯一命中的 `formatVersion` 均属于 chart.py 的官方分发逻辑。

---

## 4. RPE 格式（待样本验证）

以下描述来自通用 RPE 格式知识，**工作区内无 RPE 样本可核对**，所有字段名与语义在实现前必须用真实 RPE 谱面校验。

- 顶层: `META`（含 `RPEVersion`, `offset`, `name`, `level`, `song`, `charter` 等）, `BPMList`, `judgeLineList`
- `BPMList`: 多段 `{startTime: [n, a, b], bpm}`，即**全局**且可变的 BPM
- 时间: 拍数三元组 `[n, a, b]`，表示 `n + a/b` 拍
- 判定线: `Notes`（`type`, `startTime`, `endTime`, `positionX`, `speed`, `above`, `isFake`, `size`, `alpha`, `yOffset`, `visibleTime` 等）与 `eventLayers`（`moveXEvents`, `moveYEvents`, `rotateEvents`, `alphaEvents`, `speedEvents` 等，事件带缓动类型）
- 坐标系、角度正负号、speed 单位与 Phigros 的映射关系: **未知，需样本验证**

---

## 5. 两种格式差异与兼容性问题

| 维度 | 官方（当前） | RPE（推测） | 影响 |
|---|---|---|---|
| 版本标识 | `formatVersion` 顶层 | `META.RPEVersion`，无 formatVersion | `Chart.from_dict` 直接 KeyError（[chart.py](chart.py#L22)） |
| 偏移 | 顶层 `offset`（秒）, 当前未被使用 | `META.offset`（需验证单位，通常为毫秒） | 需映射，且单位需确认 |
| BPM | 每线一个常量 `bpm` | 全局可变 `BPMList` | **结构性不兼容**，见第 6 节 |
| 时间单位 | 1/32 拍（经 bpm 换算秒） | 拍数三元组 | 需转换 |
| 音符时间 | 单值 `time` | 拍三元组 `startTime`/`endTime` | 需转换；HOLD 时长需由 `endTime - startTime` 推导 |
| 音符位置 | `positionX`（相对线的水平偏移，×72 像素） | `positionX`（需验证单位与语义） | 需验证 |
| 假音符 | 无 | `isFake` | 需过滤，内部无字段表达 |
| 音符尺寸/透明度/偏移 | 无 | `size`, `alpha`, `yOffset` | 内部无对应，规划器忽略是否可接受需决策 |
| 判定线层 | 无 | `eventLayers` 多层叠加 | 内部仅单层事件数组 |
| 判定区域 | 可选 `blockAreaList`（非原生） | 无 | RPE 加载后 `BlockAreas([])`，NF 约束静默失效 |
| 移动坐标 | 归一化，y 翻转 | 需验证 | 需转换 |
| 旋转符号 | `pos_of` 使用 `-angle` | 需验证 | 需确认方向 |

---

## 6. 无法由现有内部结构表达的 RPE 特性

1. **全局可变 BPM（最关键）**: `JudgeLine.seconds` 只能使用单一 `bpm`。RPE 的 `BPMList` 多段变速无法直接表达，所有 `line.seconds()` / `line.time()` 调用点（algo1、algo2、algo3、algo3beta1、verify_nf 等约 10 处）都会得到错误结果。
2. **多层事件与缓动类型**: 内部 `NormalEvent` 仅有线性插值端点，没有缓动（easing）字段。RPE 的缓动曲线无法保留。
3. **假音符 `isFake`**: 无字段，必须在加载阶段过滤。
4. **音符尺寸 `size`、透明度 `alpha`、纵向偏移 `yOffset`、可见时长 `visibleTime`**: 内部 `Note` 无对应字段，`width` 为硬编码 48。
5. **判定线属性（如 `isCover`、`zOrder`、`attachUI`）**: 无对应字段。
6. **谱面级元数据（`META` 中的 name、charter 等）**: `Chart` 无对应字段，但不影响规划。
7. **非原生 `blockAreaList`**: RPE 无此字段，加载后 NF 避让约束会静默关闭，规划结果与官方谱面不可比。

---

## 7. 加载入口与文件发现的兼容性问题

- [main.py](main.py#L451) 硬编码路径 `./Assets/Tracks/{song}/Chart_{difficulty}.json`，RPE 文件的命名与存放位置未知，需扩展入口。
- 难度下拉框依赖 `file[6:-5]` 切片解析文件名（`song_selected` 函数），且过滤 `'ans' not in file`。RPE 文件名若不以 `Chart_` 开头会被误解析。
- `clear_answer_cache(chart_path)` 依赖 `chart_path + '.ans.json'`，RPE 路径需同样处理。
- `from_dict(v1)` 会原地修改输入字典（写入 `floorPosition`）。若 RPE 转换复用此逻辑，需注意副作用。

---

## 8. 最小接入方案（建议，待样本验证后确定）

目标: 不改动规划器核心，仅在加载层把 RPE 转为内部等价表示。

**方案 A（推荐）: 加载层转换 + 秒级恒定 bpm**

1. 新增 `rpe_parser.py`（或 `chart.py` 中新分支），检测 `META` 键后进入 RPE 分支，不改变现有 v1/v3 分支。
2. 基于 `BPMList` 将所有拍数三元组换算为**秒**（分段积分）。
3. 为每条判定线输出 `bpm = 1.875`，使内部 `seconds(t) = t`，从而所有现有 `seconds()` / `time()` 调用保持正确，无需改动规划器。
4. 音符 `time`、`hold`、速度事件和移动/旋转事件的时间全部写成秒。
5. 位置、角度、速度单位按样本实测标定后，映射到内部 `pos`/`angle`/`speed` 语义。
6. 过滤 `isFake` 音符；`size`、`alpha`、`yOffset` 等暂不支持，记录告警。
7. `blockAreaList` 为空时在日志中显式提示 NF 约束未启用。
8. `Chart.from_dict` 或新入口需支持 `META` 键识别，并调整 [main.py](main.py#L451) 的文件路径选择。

**方案 B（不推荐）: 改造 JudgeLine 为时间映射函数**

将 `seconds()` 改为查表式分段换算。需修改 `JudgeLine` 与所有调用点，风险面大，违背 V1 最小改动原则。

---

## 9. 风险

| 等级 | 风险 |
|---|---|
| 高 | 全局变速 BPM 无法被现有 `JudgeLine` 表达，若不做秒级归一化，时间错位会导致规划结果整体失真。 |
| 高 | RPE 字段名与单位均未经样本验证，第 4 节内容可能有误，实现前必须获取真实 RPE 谱面。 |
| 高 | RPE 无 `blockAreaList`，NF 避让静默关闭，输出看似正常但约束缺失。 |
| 中 | 假音符、尺寸、透明度等被忽略，可能与游戏实际判定不一致。 |
| 中 | 缓动曲线无法保留，位置插值与游戏不一致，影响触点精度。 |
| 中 | 文件发现与难度解析依赖命名约定，RPE 文件可能被错误解析或漏检。 |
| 低 | `from_dict` 原地修改输入，若复用可能产生副作用。 |
| 低 | `Chart.offset` 未被规划器使用，RPE `META.offset` 映射即使错误也暂无规划影响，但仍需与 UI 延迟参数区分。 |

---

## 10. 后续开发建议

1. 获取至少 2 份真实 RPE 谱面（含变速 BPM、isFake、多层事件、不同 RPEVersion），作为样本确认第 4 节字段。
2. 在不修改现有代码的前提下，编写只读脚本统计 RPE 样本的 `BPMList` 段数、缓动类型集合、`size`/`alpha`/`yOffset` 使用频率，决定哪些特性必须支持。
3. 标定坐标系与角度符号: 用同一首歌的官方谱面与 RPE 谱面对比判定线位置，确认映射公式。
4. 设计 V1 的加载层转换测试: 以已知官方谱面为金标准，构造等价 RPE 谱面，验证转换后 `Frames` 的时间戳与位置一致。
5. 明确 V1 的支持边界（建议: 变速 BPM 必须支持，缓动与 size/alpha 可暂不支持并告警）。
6. 为 NF 约束缺失的 RPE 谱面增加显式告警或禁用选项，避免静默降级。
7. 在进入 Step 2 前，确认是否需要扩展 UI 的文件发现逻辑（难度选择、answer cache 路径）。

---

## 11. 结论

现有官方解析器仅支持单一线级 BPM、单值音符时间与无缓动的线性事件，无法直接表达 RPE 的全局变速与多层事件。最小可行路径是在加载层将 RPE 全部时间归一为秒并设置恒定 `bpm = 1.875`，使现有规划器无需改动。该方案的前提是获取真实 RPE 样本以校验字段与坐标系。
