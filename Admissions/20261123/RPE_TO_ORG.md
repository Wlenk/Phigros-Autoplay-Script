# RPE 160 → Phigros ORG v3

## 使用方式

```sh
./venv/bin/python -B convert_rpe_to_org.py INPUT.rpe.json OUTPUT.org.json
```

CLI 使用本地常驻文件，拒绝符号链接和可识别的 iCloud 占位路径。输出目录须已存在，输出文件须尚不存在。Python API `convert(chart)` 返回 `(org_dict, notices)`。`META.RPEVersion` 必须是整数 `160`，其他值和缺省版本返回 `UnsupportedVersion`。不可映射的关键字段通过 `ConversionError` 报告所在路径。CLI 将提示写入 stderr，转换错误以退出码 2 返回。

## 实现

- 解析层把拍号三元组、BPM 表、Note、判定线和事件层转为独立 IR。写出层以首 BPM 为 ORG 时基，按 BPM 分段累计实际时长。跨 BPM 的线性事件在变化点按拍插值后拆分。RPE 毫秒 offset 转为 ORG 秒。
- 四类音符映射为 Tap、Hold、Flick、Drag，保留上下侧、起止时刻、横向位置和原始 RPE 音符速度标量。`floorPosition` 从判定线流速积分重算，积分原点为 tick 0。
- 按事件边界叠加各层通道，沿 `father` 链组合移动与旋转。连续分段和静态父线旋转下的线性平移可展平为 ORG 线性事件。PhiAPS 在共用端点选前一段，跳变时把前一段的终点缩到前一个可表示的浮点 tick，使切换时刻取新值。
- 坐标、角度和判定线流速沿用仓库正向转换的逆映射。流速系数为 `4.5`，依据是本地往返约定，尚未用原生 RPE 播放器校准。判定线流速的零时长段积分为零，省略其点值并逐项提示。

## 转换边界

- ORG v3 的时间轴可保存各事件和音符的实际时长，原 RPE BPM 变化表会折算进时间坐标。速度斜坡无法用 ORG 常值速度段精确积分。非线性缓动、活动父线旋转产生的子线曲线、事件重叠及父线循环均返回错误。
- Fake note、非零音符 `yOffset`、非单位 `bpmfactor`、非默认锚点以及会影响几何的曲线、缩放和控制点均有字段路径诊断。未知的谱面、判定线、事件层、事件或音符字段也会报错。
- 相机、背景、文本和纯视觉效果在范围之外。音符 `alpha`、`size`、`visibleTime` 会在提示中列出。DS AT 的 `blockAreaList` 此前存于独立 sidecar，单份 RPE 输入不含该数据。官方 DS AT 的 Hold `speed` 在正向转换时已归一到 `1.0`，因此本次保留这个 RPE 值，并通过线速积分核对 Hold 区间高度。
- 两份现有谱面均为单 BPM、单有效事件层、无父线。多 BPM、多层和父线组合在本地实谱中没有覆盖。轨道空段与父线组合也尚未用原生 RPE 播放器对照。

## 本地验证

```sh
./venv/bin/python -B -m unittest discover -s tests -p 'test_convert_rpe_to_org.py' -v
```

实测 6 项通过。DS AT 含 24 条判定线、2026 个音符，其中 278 个 Hold。对照官方本地源谱验证 BPM、offset 毫秒舍入范围、四种音符的类型、上下侧、时间、Hold 长度、横向位置，以及移动与旋转事件中点。在真实透明度跳变处验证切换前后的取值。线 2 的 `9999` 流速段横跨 4 tick，所在 112 tick 的 Hold 区间累计高度为 `373.7060643564356`。

Exoplanetary Mirage 的本地 RPE 谱面成功转出 47 条判定线和 3440 个音符，含 Tap 1152、Hold 211、Flick 1539、Drag 538。两份输出都通过 `Chart.from_dict`。零时长速度事件分别报告 4 项和 2 项。版本拒绝测试使用现有 DS AT 数据，仅替换版本号以验证解析入口。

CLI 使用本地临时目录验证。首次写出的 DS AT 含 2026 个可读取音符，stderr 输出 5 条提示。向同一文件重复转换返回退出码 2，文件字节保持一致。