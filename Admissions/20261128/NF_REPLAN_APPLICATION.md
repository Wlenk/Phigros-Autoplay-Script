# NF Replanning Application Audit

## Scope

Reviewed `algo/verify_nf.py`, `algo/algo3.py`, and `main.py` for NF second-pass planning and playback event application. Changes are limited to verification/task association, event application, focused tests, and this report. The NF search algorithm and candidate-generation strategy were not changed.

## Findings and changes

- Replanning results were previously recommendations only; successful TAP/FLICK press coordinates are now written back to the corresponding immutable `TouchEvent` DOWN record.
- The original event list index and timestamp are retained per verification task. Pointer note association is established on DOWN and cleared on UP, preserving association through MOVE and pointer reuse.
- After writing a candidate coordinate, the updated task is verified again. Failed or unappliable repairs restore the original event and remain in the report as unresolved violations.
- NF findings are printed during the task-by-task check, with note type, Note ID, timestamp, pointer ID, actual coordinate, and reason. Replanning logs distinguish original violations, successful repairs, and failed repairs; successful logs include the applied coordinate.
- `algo/algo3.py` and `main.py` required no changes for the verified playback path.

## Validation

Command: `venv/bin/python -m unittest discover -s tests -p 'test_verify_nf.py'`

Result: 66 tests passed. Focused coverage includes successful DOWN coordinate writeback, failed reverification rollback and unresolved reporting, pointer reuse/event indexing, and NF candidates that remain invalid.

## Limitations

The current replan application supports TAP_PRESS and FLICK_PRESS DOWN events. DRAG/HOLD trajectories are not rewritten by this change; their existing path constraints are preserved and unresolved violations remain explicit.

## Follow-up: device coordinate mapping (2026-11-28)

Playback coordinates pass through `Algo 1280x720 -> device pixels` in `main.py`. Two defects there could send taps to the wrong place, independently of the NF logic:

1. **Mirror off-by-one.** The mirrored x was `device_width - x`, so the point symmetric to the left letterbox edge (`xoffset`) mapped to `device_width - xoffset`, one pixel past the last valid pixel. Fixed to `device_width - 1 - x`.
2. **No screen-bounds clamp.** `round(x * scale_factor)` on an out-of-range logical coordinate (Algo3 only guards flick paths) produced negative or `> width` values that were sent verbatim in the scrcpy touch packet. Android/scrcpy resolves such a coordinate to the nearest edge, so the tap lands somewhere else while the planner believes it is on target. Coordinates are now clamped to `[0, W-1] x [0, H-1]`, both after the initial mapping and after VNF replanning, and the number of clamped points is logged.

The mapping itself moved to `algo/touch_mapping.py` (`map_events_to_device`, `clamp_events_to_device`) so it can be tested without Tk/ADB. Behaviour is otherwise unchanged: x still scales by device height and centres on a 16:9 field, y still scales directly.

A one-line geometry record is now written to `sender.log` on every run:

```
坐标映射: 设备=WxH 画面=FxH xoffset=.. scale=.. mirror=..
坐标越界截断: N 个触控点被拉回屏幕内
VNF 重规划后越界截断: N 个触控点被拉回屏幕内
```

This makes the actual resolution, letterbox offset, scale factor and mirror state auditable from a single log line, instead of being inferred.

### Validation

- `python -m unittest tests.test_device_mapping` — 11 tests: 16:9 centring on 2400x1080 and 2340x1080, mirror symmetry and the `x == device_width` regression, negative/top/bottom overflow clamping, post-replan clamping, and preservation of timestamp/action/pointer.
- `python -m unittest discover -s tests -p 'test_*.py'` — 115 passed, 1 pre-existing environment error (`import main` needs `ttkbootstrap`, not installed in this interpreter).
- `python -m py_compile main.py algo/touch_mapping.py algo/verify_nf.py`, `git diff --check` — clean.

### Not changed

The 16:9 letterbox assumption and the VNF-off MOVE-drop policy are untouched: neither can be confirmed or disproven without a run log, and changing them would alter working behaviour. The new geometry line is what will settle it.
