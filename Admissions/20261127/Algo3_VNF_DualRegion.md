# PhiAPS Algo3 上下双区域 VNF

## 行为与执行链

- 播放入口先运行 Algo3，再把谱面坐标缩放到设备坐标并按设置水平镜像，随后才进入 VNF。`y = round(chart_y * device_height / 720)`，`yoffset` 恒为 0，纵向不翻转，因此 VNF 天然工作在设备最终物理像素。见[播放入口](../../main.py)。
- [VirtualNoiseField](../../algo/verify_nf.py) 封锁上下两端，各占设备最终物理像素：顶部 `0 ≤ y < 85`，底部 `H - 85 < y < H`。安全带为 `85 ≤ y ≤ H - 85`；1440 高设备即 `[85, 1355]`，720 高设备即 `[85, 635]`。`top_px` 或 `bottom_px` 为 0 表示该侧不生效，两侧同取 0 时整个 VNF 旁路。`safe_top = ceil(top_px)`，`safe_bottom = min(floor(H - bottom_px), ceil(H) - 1)`，因此 `y = 85` 与 `y = H - 85` 均可用，`y = 84` 与 `y = H - 84` 受保护。
- 区域判定 `is_covered()` 先要求 `0 ≤ x < W`，再匹配两侧区间；`margin` 为 `None` 时按 0 处理，供真实 NF 采样复用。
- [NFMapper 与 PathReplanner](../../algo/verify_nf.py) 使用独立的 `VirtualNoiseField`，不再构造 `NFMapper(None, virtual_field=...)`。谱面真实 NF 仍由 Algo3 在谱面坐标中处理，规则和输入保持原样，VNF 阶段不读取也不改写真实 NF。
- `replan_event_paths()` 以指针的 DOWN 到 UP 为单位重规划整条路径，覆盖 TAP、FLICK、HOLD 和 DRAG。`hit_top = low < safe_top`、`hit_bottom = high > safe_bottom`（`low`/`high` 为整段纵向最小值/最大值，Algo3 生成的屏幕外负 `y` 或超出下端的点同样算侵入）。两区都未被侵入的手势原样返回。
- 空间足够（`span ≤ band`）时整段取位移绝对值更小的一侧平移，形状不变；空间不足时以 `band / span` 统一压缩纵向位移，顶部侵入以 `safe_top` 为锚点，仅在底部侵入时贴 `safe_bottom` 锚定。每个点 `round` 后再夹取到 `[safe_top, safe_bottom]`，整条路径连续，不逐点跳边。
- 相邻不同位置之间每 8ms 补一个 MOVE（位置线性插值），同一毫秒的连续事件复用该毫秒的首个触点，避免同毫秒抖动。原事件的时间戳、动作与 Pointer 身份全部保留，插入点只追加 MOVE，不改变原有判定时间。
- 勾选「忽略 VNF」（默认关闭）后 `use_vnf` 为假，不构造 `VirtualNoiseField`、不调用 `replan_event_paths`，顶部与底部两区完全不参与；`TouchSender` 同时退回 `preserve_moves=False` 的原有发送策略。`ignore_vnf` 只影响 Algo3 与 Algo3beta1 的播放，真实 NF 处理路径不变。
- 两种启动方式均消费同一份按时间排序的事件流，VNF 开启时保留迟到 MOVE。[DeviceController](../../control.py) 将最终坐标写入触控包。设备或系统卡顿仍可能造成实际发送晚于计划。

## 边界与缩放

- 1440 高、两倍缩放：谱面 `y = 42` 映射到 `y = 84`，落在顶部虚拟区并被抬到 `y = 85`；谱面 `y = 42.5` 映射到 `y = 85`，保留原位。谱面 `y = 677.5` 映射到 `y = 1355`，可用；`y = 678` 映射到 `y = 1356`，被压到 `y = 1355`。
- 720 高原生：`y = 84` 受保护，`y = 85` 可用，`y = 635` 可用，`y = 636` 受保护。
- 水平镜像只改 `x`（`x = W - x`），不参与纵向判定；`is_covered()` 对 `x ≥ W` 直接返回假，镜像后的 `x` 仍在 `[0, W]` 内，不影响上下区域的匹配。
- 高度不足以同时容纳两区时（`safe_top > safe_bottom`，例如 400×160 且两侧各 85px）抛出 `ValueError('屏幕高度不足，VNF 上下区域之间没有可用的触控像素')`，不静默退化为单区域。

## 本地验证

- 6 项 VNF 定向测试全部通过，覆盖双区域边界与真实 NF 隔离、静止 TAP/HOLD、FLICK/DRAG 越区与 8ms 插值、短屏压缩与同毫秒复用、无可用带报错与空区域旁路、两种启动方式的发送链。用例见 [test_verify_nf.py](../../tests/test_verify_nf.py)：`test_dual_region_boundaries_and_real_mapper_are_independent`、`test_static_tap_and_hold_in_both_regions_preserve_timing_and_pointers`、`test_flick_and_drag_leave_both_regions_and_interpolate_affected_gestures`、`test_short_screen_compresses_into_safe_band_and_same_millisecond_does_not_jump`、`test_screen_without_safe_band_raises_and_empty_field_is_bypassed`、`test_playback_sends_replanned_packets_or_bypasses_vnf`。
- 边界用例：1280×720 得到 `(85, 635)`，`y = -1/0/84/85/635/636/719/720` 与 `x = 1280` 逐一核对，单侧关闭时只封锁对应一端。真实 NF 用覆盖触控 `y ∈ [260, 460]` 的 Block Area 验证隔离：真实 NF 覆盖 `y = 300/360`，不覆盖 `y = 84/700`；虚拟区不覆盖 `y = 300/360`。
- 发送链测试用模拟的 2560×1440 设备和谱面输出，运行实际队列消费与触控包编码。谱面顶部 `y = 20` 映射到 `y = 40`，被抬到 `y = 85`；安全带内 `y = 60` 保持 `y = 120`；底部 `y = 700` 映射到 `y = 1400`，被压到 `y = 1355`。旁路时三类触控包分别保留 `40 / 120 / 1400`，且不产生插值 MOVE。镜像场景下 `x` 取 `2560 - x`。
- 额外做了一次离线属性扫描：4000 组随机手势（屏幕高 300–1920，含屏幕外坐标、0–5 个中间 MOVE、0–400ms 时长）经重规划后，全部输出点落在安全带内，原时间戳一个不丢，原事件的「动作 + Pointer」顺序保持为各时间戳前缀，新增点全部是 MOVE。该脚本为临时文件，未入库。
- NF、Algo3 指针和 DRAG 聚焦回归共 82 项，81 项通过。唯一失败 `test_replan_tap_still_in_nf_rejected` 属既有基线问题：真实 NF 闭环在修改前的 `HEAD` 中也产生相同失败，返回的 TAP 重规划位置为 `(1272.0, 360.0)`，与本次双区域改动无关。
- 验证全程离线，未启动 GUI 更新线程，未访问云端或 iCloud。真机判定未验证。

## 与 20261126 单区域版本的差异

- 保护范围由顶部 120px 改为上下各 85px；`Admissions/20261126/Algo3_VNF.md` 中的 `y = 120`、`118 → 120` 等数值不再适用。
- 重规划从「整体下移、不足则压缩」扩展为「双向避让」：位移绝对值更小的一侧优先，压缩时按侵入侧选定锚点。
- `NFMapper` 的 `virtual_field` 分支不再被 VNF 使用。`VirtualNoiseField(..., top_px=120, bottom_px=0)` 只封锁顶部，实测 `safe_bottom` 为 719，即维持单区域版本「上界为 `ceil(H) - 1`」的取值，可用于对照旧行为。
- 定向测试由 5 项增至 6 项，新增短屏压缩、无可用带报错、双区域静态路径等覆盖。
