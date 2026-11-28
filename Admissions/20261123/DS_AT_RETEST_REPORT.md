# DS AT RPE 重新转换检查报告

日期：2026-11-23

## 执行命令

```sh
./venv/bin/python -B convert_ds_at_to_rpe.py
```

转换器未修改，算法与参数保持不变。转换器固定写入 `DS_AT.rpe.json` 和 `DS_AT.unmapped.json`，因此运行前先备份旧输出。

## 文件

| 文件 | 说明 | SHA-256 |
|---|---|---|
| `Admissions/20261123/DS_AT_retest.rpe.json` | 本次重测 RPE 谱面副本 | `f33aa0aa0aaacf84e7d8fb2a8a17c46c8da562cd365f8f0914874160f25c7864` |
| `Admissions/20261123/DS_AT.rpe.json` | 转换器重写后的正式输出 | `f33aa0aa0aaacf84e7d8fb2a8a17c46c8da562cd365f8f0914874160f25c7864` |
| `Admissions/20261123/DS_AT.unmapped.json` | 转换器重写后的 sidecar | `d34ab6588914251d18291e8259a628ee6602202ca82b0d492a7a3e6ab8749d9f` |
| `Admissions/20261123/retest_backup_20261123/DS_AT.rpe.json` | 运行前旧谱面的备份 | `f33aa0aa0aaacf84e7d8fb2a8a17c46c8da562cd365f8f0914874160f25c7864` |
| `Admissions/20261123/retest_backup_20261123/DS_AT.unmapped.json` | 运行前旧 sidecar 的备份 | `d34ab6588914251d18291e8259a628ee6602202ca82b0d492a7a3e6ab8749d9f` |

## 检查结果

| 项目 | 结果 | 源谱 |
|---|---|---|
| JSON 合法性 | 通过，未出现 NaN 或 Infinity | 不适用 |
| RPEVersion | 160 | 不适用 |
| 判定线数 | 24 | 24 |
| Note 总数 | 2026 | 2026 |
| `numOfNotes` 合计 | 2026 | 2026 |
| Hold 数量 | 278 | 278 |
| BPM | 202.0 | 202.0 |
| 时间范围（拍） | 16.0 至 494.0 | 不适用 |

## 结论

- 重新转换输出与旧版 SHA 完全一致，转换结果可复现。
- 两份备份与运行前的旧输出一致，未覆盖任何旧文件。
- `DS_AT_retest.rpe.json` 与正式 `DS_AT.rpe.json` 内容一致。
- 未访问云端、iCloud 或同步文件，未修改其他模块。
- 本次检查不验证 Phira 运行时的几何或渲染结果。
- 转换器输出的 sidecar 仍保留 NF 数据和瞬时速度事件。
