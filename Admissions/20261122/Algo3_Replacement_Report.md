# Algo3 替换报告

日期：2026-11-22

## 变更摘要

- 将 beta1 实现整文件复制为正式 Algo3，保留 NF 绕行、拖动迁移、路径重规划及最终路径校验。`cmp` 确认两个实现文件逐字节一致。[正式实现](../../algo/algo3.py) · [原 beta1](../../algo/algo3beta1.py)
- GUI 仅列出 `algo1`、`algo2`、`algo3`。旧的 `algo3beta1` 选项值仍可调用正式入口。`solve(chart, stats=None)` 保持兼容，正式入口也接受 beta1 的 `violations_out` 和 `drag_out` 可选参数。[GUI 调用](../../main.py#L459) · [求解入口](../../algo/algo3.py#L623)
- 现有拖动迁移和移动 NF 防护测试改为导入正式入口。保留原 beta1 文件，历史脚本可继续导入。[迁移测试](../../tests/test_algo3beta1_drag_relocation.py)

## 测试结果

使用本地 Python 3.13.16 虚拟环境执行规划器和诊断模块的测试。

```sh
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 ./venv/bin/python -B -m pytest -q -p no:cacheprovider tests phigros_diagnostic/tests
```

结果为 **120 项通过，1 项失败**。唯一失败的是 `TestPathReplannerClosedLoopVerification.test_replan_tap_still_in_nf_rejected`。该用例预期返回 `None`，实际找到了 `(1272.0, 360.0)`。从本地 Git 对象在内存中加载替换前的 Algo3 后，单独运行该用例，复现了相同失败与坐标。此次保留原断言及重规划行为。[失败用例](../../tests/test_verify_nf.py#L875)

`cmp` 和 `git diff --check` 均通过。验证在本地进行，未访问云端、iCloud 或云端同步文件。

## 遗留问题

- NF 验证器已有一项基线失败。若后续修复，需核实用例中的噪域是否应覆盖屏幕边缘，再确认期望返回值。
- 仍同时导入正式 Algo3 和历史 beta1 的离线脚本现在会比较相同实现，不能复原替换前的两版对照。历史脚本保留原样。[离线对照脚本](../../tools/audit_ds_at_baseline.py)
- 本次验证覆盖离线测试，未运行 GUI 或连接设备进行实机验证。