# SPEED_SCALE and Hold speed audit (DS AT → RPE)

Scope: read-only audit of `SPEED_SCALE` and the Hold `speed = 1.0` rule in `convert_ds_at_to_rpe.py`. No code changed. No cloud, iCloud, or synced content accessed.

## 1. Definitions

- `SPEED_SCALE = 4.5` (`convert_ds_at_to_rpe.py`, line 16). A global multiplier. No derivation is recorded in the code.
- Hold `speed=1.0`: for `type == 3` (Phigros Hold), the RPE note `speed` is set to `1.0` instead of the source `note['speed']`.

## 2. Data flow

1. Source line `speedEvents[i].value` (Phigros units) → `value × 4.5` → RPE line `speedEvents[].start/end` (`event(..., speed=True)`, no easing fields).
2. Instantaneous events (`startTime == endTime`) take the same path as ranged events and are emitted as zero-length RPE speed events. Four exist, with values `999`, `8.0`, `999`, `0.0`.
3. Tap, Drag, and Flick notes: RPE note `speed = note['speed']`.
4. Hold notes: RPE note `speed = 1.0`.

## 3. Source data check (read-only)

| Source type | Count | Source `note.speed` | Notes |
|---|---|---|---|
| 1 (Tap) | 1033 | always `1.0` | Speed is not per-note |
| 2 (Drag) | 581 | always `1.0` | Same |
| 4 (Flick) | 134 | `1.0` in 131 of the top rows | Same |
| 3 (Hold) | 278 | varies: `8.0`, `19.6`, `2.4`, `2.45`, `1.3`, `1.8`, `242.0`, … | Equals the active line `speedEvents` value at the Hold start in 278/278 cases |

Implications:
- Tap, Drag, and Flick notes carry no per-note speed. Their scroll is driven entirely by the line `speedEvents`, scaled by `SPEED_SCALE`. Setting RPE note `speed = 1.0` for them matches the source.
- Hold notes carry a per-note speed that is a copy of the line speed. Writing both the note speed and the scaled line speed would apply the speed twice. Setting RPE Hold `speed = 1.0` removes the duplicate. This is consistent with the 278/278 match.

## 4. Effect on falling speed and Hold length

- Tap, Drag, Flick fall speed: proportional to `4.5 × value` from line `speedEvents`. Correct only if `4.5` is the true unit ratio between Phigros speed and RPE line speed. Unverified (see Section 5).
- Hold fall speed: the same as the line, via line events. Not doubled.
- Hold length: the RPE hold length is set by `startTime` and `endTime` (beat-based, verified exact at 278/278). `speed` does not change the duration in the converter. Whether RPE scales hold body length by note speed is not verified. Under `speed=1.0` the body length is not scaled by the Hold's per-note speed.

## 5. Assessment

Reasonable:
- Hold `speed = 1.0` is correct given the 278/278 duplication. It is per-item and avoids global compensation.
- Tap, Drag, Flick at `speed = note.speed` (always `1.0`) are neutral.

Not verified:
- `SPEED_SCALE = 4.5` is a global constant with no documented origin in the code. It is the only multiplier on fall speed for all notes. The earlier instruction was to avoid global scale compensation. If the real ratio is not 4.5, every note's fall speed is off by the same factor.
- Instantaneous values `999` become `4495.5` in RPE. This is a sentinel-like value in the source. Its RPE behavior is unverified and may cause notes to move off-screen or fly. It should be checked in Phira, or treated as a suspected defect.
- RPE semantics for note `speed` on Holds and for speed events at value `0.0` (`0.0 × 4.5 = 0`) are unverified locally. No RPE spec or runtime is available here, and no Android device is connected.

## 6. Recommended next steps

1. Derive or document the `4.5` ratio from a known-good reference (for example, a native RPE chart of comparable speed), or drop the global scale and test one line.
2. Decide how to handle the `999` instantaneous values (skip, clamp, or keep as-is) and record the choice.
3. Verify Hold body length and fall speed in Phira using the test package. This is blocked without a device.
