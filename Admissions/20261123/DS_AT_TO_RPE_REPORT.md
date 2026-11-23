# DS AT to RPE Conversion Report

## Summary

Converted the local official Phigros format v3 chart for **Desultory Signals AT** into an RPE-style chart, prioritizing notes, timing, BPM, judge-line movement, rotation, visibility, and speed animations. The original chart was read-only and was not modified.

This is a static, data-level conversion. A local Phira test package is present at `Assets/DesultorySignalsConvertTest/`, including audio, jacket, manifest, chart, and ZIP package. Phira import and playback were **not** tested because no Android device is connected. Successful runtime compatibility is therefore not claimed.

## Files

- Converter: `convert_ds_at_to_rpe.py`
- Generated chart: `Admissions/20261123/DS_AT.rpe.json`
- Unmapped-data sidecar: `Admissions/20261123/DS_AT.unmapped.json`
- Unmodified source: `Assets/Tracks/DesultorySignals.technoplanet.0/Chart_AT.json`

Run from the repository root:

```sh
./venv/bin/python -B convert_ds_at_to_rpe.py
```

Optional media basenames can be supplied for packaging/import in Phira:

```sh
./venv/bin/python -B convert_ds_at_to_rpe.py --song audio.ogg --background jacket.png
```

The output references media by basename only. The script does not copy or transcode media. The user must provide compatible media files in the Phira package/import location.

## Source and output counts

- Source format: official `formatVersion: 3`; 24 judge lines; one shared BPM of 202; offset 0 ms.
- Source notes: 1,754 above and 272 below, 2,026 total.
- Source note type / target RPE type mapping: official 1 tap -> RPE 1; official 2 drag -> RPE 4; official 3 hold -> RPE 2; official 4 flick -> RPE 3.
- Holds: 278, represented with distinct start and end beat triples; Hold-local RPE speed is neutralized to 1.0 because the source Hold speed duplicates its active judge-line speed.
- Output: 24 judge lines, 2,026 notes, one BPM segment, 76,415 X-move events, 76,415 Y-move events, 29,757 rotation events, 34,803 alpha events after clipping/splitting, and 1,172 speed events (including four instantaneous events).
- Twenty-five alpha events exceed the RPE 0-255 opacity range. They were clipped to the representable range. Ramps crossing opacity boundaries were split at the crossing time so the clipped linear curve is retained; original event data is in the sidecar.
- Source SHA-256 recorded by the converter: `c9807022245ac1ae9299760422518d124dcffbdbbef448a0c4ade515265b517c`.

## Conversion details

### Time and BPM

Official chart ticks use the repository's established seconds conversion, `seconds = ticks * 1.875 / bpm`; therefore one beat is 32 ticks. The converter maps each tick time to an RPE beat triple using `ticks / 32`, reduced to a rational fraction. Holds use `time + holdTime` for their end. The source's single shared BPM becomes one RPE BPM segment at beat zero. Offset milliseconds are copied to RPE metadata.

The generated chart uses a zero beat origin and does not shift notes for audio offset. Whether Phira applies `META.offset` with the intended sign and unit must be checked on import/playback.

### Notes and coordinates

Note type mapping is explicit in the converter; this is important because official Phigros numbering and RPE numbering differ. `notesAbove` and `notesBelow` map to RPE `above=1` and `above=2`. Note speed is copied. RPE-only fields without an official equivalent are filled with conservative defaults (`alpha=255`, `isFake=0`, `size=1`, `visibleTime=999999`, `yOffset=0`).

Official note X is in lane units used by the existing project model, which places one lane unit at 72 pixels. RPE judge-line movement is normalized around 0.5. To keep the visible note displacement consistent with that local model, RPE note X is set to `official positionX * 72 * 1350 / 1280`; this assumes an RPE playfield width of 1350 units. This coordinate scale is a reasoned conversion, **not** confirmed by importing the result into Phira. Validate tap positions on-device, especially near the left and right edges.

### Judge-line animation

- Official normalized movement X/Y is converted around center 0.5 to RPE event values using 1350 X units and 900 Y units, respectively.
- Rotation sign is negated to match the existing screen-coordinate convention used by the project (`pos_of` rotates note offset by negative line angle). Confirm direction in Phira.
- Official line visibility is clamped from 0..1 to RPE alpha 0..255. Values outside that range are recorded in the sidecar. Linear ramps are split where they cross 0 or 1.
- Official speed-event values are multiplied by 4.5 to convert the source scroll-speed scale to the RPE event scale used by the converter. Hold `note.speed` is not copied: all 278 source Holds have `note.speed` exactly equal to the active judge-line speed at their start, so copying it as well applies the speed twice. Non-Hold note speed remains copied. Phira visual/playback equivalence of the RPE scale remains unverified.
- Four zero-duration source speed events are emitted as zero-duration RPE speed events. Their source addresses and full values are also retained in the sidecar under `instantaneousSpeedEvents`.
- Source event time intervals are contiguous within each event list and all non-zero animation events are represented as linear RPE events. Easing/curve metadata beyond linear behavior does not exist in these official event records.

## Compatibility and fidelity limitations

1. **Phira import is unverified.** A syntactically valid RPE-like JSON file is not proof that a particular Phira build accepts it. This converter targets the observed RPEVersion 160 field layout; Phira may require additional metadata, package files, or schema constraints.
2. **Package media names differ from converter defaults.** The local test package has audio and jacket assets, but they are named `music__ba7352ed9f.wav` and `Desultory_Signals_jacket.webp`; the generated chart's defaults are references only. The converter accepts basename overrides. No media was sourced from cloud or network.
3. **Judge-line styling and grouping are approximated.** Output uses `line.png`, one default group, center anchor, and neutral size/skew/y controls. The official chart does not encode the full RPE renderer's texture, GIF, parent/father, or control semantics.
4. **Block areas are not converted.** The official chart has 160 `blockAreaList` entries. The local RPE format audit found no RPE `blockAreaList` or equivalent NF field; emitting the Phigros-specific structure under an unknown RPE key would not establish that Phira uses it. The complete original entries, including rectangle bounds, enable/disable times, subtract flags, and move/rotate/scale events, are preserved under `sourceFields./.blockAreaList` in `DS_AT.unmapped.json`. NF gameplay obstruction behavior is lost in the generated chart.
5. **Floor positions are not an RPE note field.** Every original `floorPosition` is retained in the sidecar for all 2,026 notes, but no equivalent is emitted. Scroll appearance may differ because RPE derives note travel from its speed-event model.
6. **Instantaneous speed changes are represented as point events.** All four source zero-duration events are emitted, but whether Phira applies a zero-duration speed event as intended needs playback validation. Their original data and source addresses are also listed in the sidecar.
7. **Opacity outside 0..1 is clipped.** This is necessary for the selected RPE alpha scale and changes source values outside that range. Original events are retained in the sidecar.
8. **Media timing, offset sign, movement/rotation sign, coordinate width, speed scale, Hold rendering, and instantaneous speed behavior need device validation.** These are the main risks to visual/gameplay fidelity.
9. Other source-only fields, if present, are not silently dropped: fields outside the converter's recognized set are preserved under `sourceFields` in the sidecar. The sidecar also records the source SHA-256, original floor positions, omitted instantaneous speed events, and original out-of-range opacity events.

The JSON files are data artifacts, not an import-ready Phira package: they do not bundle or create audio, jacket artwork, or any package manifest required by the target client.

## Validation performed

- Converter executed successfully: 24 lines and 2,026 notes generated.
- Independent reconciliation checked every output note's type, start/end time, above/below side, X displacement, speed, and fake flag against the source.
- Every movement, rotation, and speed event, including all four zero-duration speed events, was checked against its source interval and converted values.
- Every one of the 278 Holds was reconciled individually: start and end beat triples map exactly to the source ticks, duration error is zero, and RPE Hold-local speed is 1.0. All 278 source Hold speeds equal the active source judge-line speed at their start.
- All 34,803 output alpha segments were checked against the clipped source linear curve at five points per segment, including split boundaries.
- The original source hash matches the value saved in the sidecar; source chart remained untouched.
- Pylance reported no errors in the converter.
- The local test package's ZIP contains audio, jacket, manifest, and an earlier generated chart. The corrected converter output was not written over the user's test-package directory or ZIP. No Android device was connected (`adb devices` returned no devices), so Phira import/playback, audio synchronization, NF behavior, and visual equivalence remain unverified.

## Recommended import checks

1. Package the generated chart with the local audio and jacket assets, passing their actual basenames to the converter, and use Phira's expected package structure.
2. Confirm Phira accepts the file and opens all 24 lines without a parse warning.
3. Compare several known taps and holds, including early, late, and negative/large X positions; confirm both playfield edges.
4. Inspect a line with movement, rotation, disappearance, and speed changes; check sign, scale, event continuity, and the four omitted instantaneous speed changes.
5. Compare audio start and first notes to verify offset handling, then review the dense mid-chart animations and the source block areas' gameplay effect.
