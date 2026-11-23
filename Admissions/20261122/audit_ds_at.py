import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from algo import algo3beta1 as beta
import block_area as nf
from chart import Chart
from note import Note

CHART = 'Assets/Tracks/DesultorySignals.technoplanet.0/Chart_AT.json'
KINDS = {Note.TAP: 'TAP', Note.FLICK: 'FLICK', Note.DRAG: 'DRAG', Note.HOLD: 'HOLD_HEAD'}


def candidates(chart, start, end):
    seen = set()
    note_id = 0
    for line in chart.judge_lines:
        for note in line.notes_above + line.notes_below:
            note_id += 1
            hit = round(line.seconds(note.time) * 1000)
            degrees = line.angle(note.time)
            angle = -math.radians(degrees)
            center_x, center_y = line.pos(note.time)
            pos = (center_x + note.x * 72 * math.cos(angle),
                   center_y + note.x * 72 * math.sin(angle))
            key = (hit, note.typ, round(pos[0], 1), round(pos[1], 1))
            if key in seen:
                continue
            seen.add(key)
            if start <= hit < end:
                event = hit + beta.flick_start if note.typ == Note.FLICK else hit
                yield KINDS[note.typ], hit, event, note_id, pos, angle, nf.judge_line_ends((center_x, center_y), degrees)
            if note.typ == Note.HOLD:
                last = hit + math.ceil(line.seconds(note.hold) * 1000)
                for sample in range(max(hit + 1, start), min(last + 1, end)):
                    tick = line.time(sample / 1000)
                    yield 'HOLD_BODY', hit, sample, note_id, line.pos_of(note, tick), -math.radians(line.angle(tick)), None


def audit(chart, start, end):
    blocks = chart.block_areas
    allocator = beta.PointerAllocator(max_pointers=None)
    rows = []
    for kind, hit, event, note_id, pos, angle, ends in candidates(chart, start, end):
        pos = beta.recalc_pos(pos, math.sin(angle), math.cos(angle))
        normal_x, normal_y = -math.sin(angle), math.cos(angle)
        path = None
        reason = None
        if kind in ('TAP', 'HOLD_HEAD'):
            found, reason = beta.find_clear_press(blocks, event, pos, beta.release_ms, ends,
                                                  beta.MIN_DIST, normal_x, normal_y)
            cap = beta.MAX_RELOCATION_DISTANCE
            if found is not None:
                assert nf.point_line_distance(found, ends) >= beta.MIN_DIST
                assert all(beta._point_clear(blocks, sample, *found)
                           for sample in range(event, event + beta.release_ms + 1, 5))
        elif kind == 'FLICK':
            note = beta.SimpleNote(Note.FLICK, event, pos, angle, ends, note_id)
            original = (*pos, math.sin(angle) * beta.flick_scale_factor, math.cos(angle) * beta.flick_scale_factor)
            path = original if beta.flick_path_clear(blocks, event, *original, ends, beta.MIN_DIST) else None
            if path is None:
                path, reason = beta.find_clear_flick(blocks, event, note, beta.MIN_DIST)
            found = path[:2] if path is not None else None
            cap = beta.MAX_RELOCATION_DISTANCE
            if path is not None:
                assert beta.flick_path_clear(blocks, event, *path, ends, beta.MIN_DIST)
        else:
            allocator.now = event
            note = beta.SimpleNote(Note.DRAG, event, pos, angle, ends, note_id)
            found = allocator._drag_pos(note, blocks, None)
            cap = beta.DRAG_MAX_RELOCATION
            if found is not None:
                assert beta._point_clear(blocks, event, *found)
                assert abs((found[0] - pos[0]) * normal_y - (found[1] - pos[1]) * normal_x) < 1e-6
        distance = math.dist(pos, found) if found is not None else None
        if distance is not None:
            assert distance <= cap + 1e-6
        rows.append(dict(kind=kind, note_id=note_id, hit_ms=hit, event_ms=event,
                         x=pos[0], y=pos[1], found_x=found[0] if found is not None else None,
                         found_y=found[1] if found is not None else None,
                         flick_dx=path[2] if path is not None else None,
                         flick_dy=path[3] if path is not None else None,
                         distance_px=distance, result=reason.name if reason else
                         'NOT_FOUND_ON_NORMAL' if found is None else 'ORIGIN' if distance == 0 else 'RELOCATED'))
    return sorted(rows, key=lambda row: (row['event_ms'], row['note_id']))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--start', type=int, default=60000)
    parser.add_argument('--end', type=int, default=70000)
    parser.add_argument('--write-csv', action='store_true')
    args = parser.parse_args()
    if not 60000 <= args.start < args.end <= 70000:
        parser.error('expected 60000 <= start < end <= 70000')
    if args.write_csv and (args.start, args.end) != (60000, 70000):
        parser.error('CSV output is reserved for the full audit window')
    chart_bytes = (ROOT / CHART).read_bytes()
    rows = audit(Chart.from_dict(json.loads(chart_bytes)), args.start, args.end)
    for kind in sorted({row['kind'] for row in rows}):
        group = [row for row in rows if row['kind'] == kind]
        distances = [row['distance_px'] for row in group if row['distance_px'] is not None]
        print(kind, len(group), dict(Counter(row['result'] for row in group)),
              'witness_gt_200', sum(distance > 200 + 1e-6 for distance in distances),
              'max_distance', round(max(distances, default=0), 2),
              'affected_note_ids', len({row['note_id'] for row in group if row['distance_px'] is None}))
    for row in rows:
        if row['kind'] != 'HOLD_BODY' and (row['distance_px'] is None or row['distance_px'] > 200 + 1e-6):
            print(row)
    print('caps:', beta.MAX_RELOCATION_DISTANCE, beta.DRAG_MAX_RELOCATION, 'margin:', nf.MARGIN,
          'min_line_distance:', beta.MIN_DIST, 'press_ms:', beta.release_ms, 'drag_step_px:', beta.DRAG_SEARCH_STEP)
    for name in (CHART, 'block_area.py', 'algo/algo3beta1.py', 'chart.py', 'judge_line.py', 'note.py', 'utils.py'):
        digest = hashlib.sha256(chart_bytes if name == CHART else (ROOT / name).read_bytes()).hexdigest()
        print(digest, name)
    if args.write_csv:
        with Path(__file__).with_name('DS_AT_0100_0110_reachability.csv').open('w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


if __name__ == '__main__':
    main()