import argparse
import json
import math
from bisect import bisect_right
from dataclasses import dataclass, replace
from fractions import Fraction
from pathlib import Path

from convert_ds_at_to_rpe import NOTE_TYPES, NOTE_X_SCALE, OUTPUT, ROOT, SOURCE, SPEED_SCALE, local_source


@dataclass(frozen=True)
class Event:
    start: Fraction
    end: Fraction
    first: float
    last: float
    floor: float | None = None

    def speed(self, time):
        ratio = float((time - self.start) / (self.end - self.start))
        return self.first + ratio * (self.last - self.first)

    def height(self, time):
        return self.floor + float(time - self.start) * (self.first + self.speed(time)) / 2


class Timeline:
    def __init__(self, events, *, integrate=False):
        self.events = []
        self.reconstructed_floors = sum(event.floor is None for event in events)
        self.reversed = [index for index, event in enumerate(events) if event.end < event.start]
        self.unordered = [index for index in range(1, len(events))
                          if events[index].start < events[index - 1].start]
        self.instant = [(index, event.start, event.first) for index, event in enumerate(events)
                        if event.start == event.end]
        self.segments = []
        floor = 0.0
        previous_end = None
        self.gaps, self.overlaps = [], []
        for index, event in enumerate(events):
            if event.floor is None:
                event = replace(event, floor=floor)
            self.events.append(event)
            if event.end <= event.start:
                continue
            if previous_end is not None and previous_end != event.start:
                (self.gaps if event.start > previous_end else self.overlaps).append(index)
            floor = event.height(event.end)
            self.segments.append(event)
            previous_end = event.end
        self.starts = [event.start for event in self.segments]
        self.cuts = {time for event in events for time in (event.start, event.end)}
        self.end = max((event.end for event in events), default=Fraction(0))
        self.integrate = integrate

    @property
    def usable(self):
        return not (self.reversed or self.unordered or self.overlaps)

    def at(self, time):
        index = bisect_right(self.starts, time) - 1
        if index >= 0 and time < self.segments[index].end:
            return self.segments[index]
        return None

    def height(self, time):
        if not self.integrate:
            return next((event.floor if event.start == event.end else event.height(time)
                         for event in self.events if event.start <= time <= event.end), None)
        index = bisect_right(self.starts, time) - 1
        if index < 0:
            return 0.0
        event = self.segments[index]
        return event.height(min(time, event.end))


def number(value):
    return Fraction(str(value))


def rpe_beat(triple):
    whole, numerator, denominator = triple
    return Fraction(whole) + Fraction(numerator, denominator)


def local_chart(path):
    path = Path(path).absolute()
    if not path.is_relative_to(ROOT) or '..' in path.parts:
        raise ValueError('Chart path must be inside the local workspace')
    return json.loads(local_source(path))


class Result:
    def __init__(self, tolerance):
        self.tolerance = tolerance
        self.metrics = {}
        self.lines = []
        self.notes = []
        self.skipped_lines = []
        self.hold_beyond = {'latest_note_start': [], 'last_pgr_event_end': []}
        self.missing_pgr_intervals = 0
        self.note_metrics = {}

    def observe(self, metric, source, target, time, line, note=None, limit='point'):
        delta = target - source
        location = dict(time_s=float(time), line=line, note=note, limit=limit,
                        pgr=source, rpe=target, delta=delta)
        tables = (self.metrics, self.note_metrics) if note is not None else (self.metrics,)
        for table in tables:
            stat = table.setdefault(metric, dict(max_error=None, first=None))
            if stat['max_error'] is None or abs(delta) > abs(stat['max_error']['delta']):
                stat['max_error'] = location
            first = stat['first']
            if abs(delta) > self.tolerance and (first is None or float(time) < first['time_s']):
                stat['first'] = location
        return location


def event_summary(timeline):
    return dict(count=len(timeline.events), first_start_s=float(timeline.events[0].start)
                if timeline.events else None, last_end_s=float(timeline.end),
                reconstructed_floors=timeline.reconstructed_floors,
                reversed=timeline.reversed, unordered=timeline.unordered, gaps=timeline.gaps,
                overlaps=timeline.overlaps, zero_length=[(index, float(time), speed)
                                                        for index, time, speed in timeline.instant])


def compare_notes(result, line_index, source_line, target_line, pgr, rpe, tick, beat, scale, origin,
                  legacy_hold_model):
    source_notes = [(side, index, note) for side in (1, 2)
                    for index, note in enumerate(source_line['notesAbove' if side == 1 else 'notesBelow'])]
    source_notes.sort(key=lambda item: number(item[2]['time']))
    target_notes = target_line.get('notes', []) or []
    if len(source_notes) != len(target_notes):
        raise ValueError(f'Note count differs on line {line_index}')
    latest_start = max((tick(note['time']) for _, _, note in source_notes), default=None)
    for target_index, ((side, source_index, source), target) in enumerate(zip(source_notes, target_notes)):
        note = dict(side=side, source=source_index, rpe=target_index, type=source['type'])
        start = tick(source['time'])
        end = start + tick(source['holdTime'])
        target_start, target_end = beat(target['startTime']), beat(target['endTime'])
        if (target['type'] != NOTE_TYPES[source['type']] or target['above'] != side
                or not math.isclose(target['positionX'], source['positionX'] * NOTE_X_SCALE)
                or abs(float(target_start - start)) > 1e-6):
            raise ValueError(f'Cannot pair note on line {line_index}: {note}')
        row = dict(line=line_index, note=note, start_s=float(start), end_s=float(end),
                   rpe_start_s=float(target_start), rpe_end_s=float(target_end))
        result.note_metrics = row['metrics'] = {}
        result.notes.append(row)
        result.observe('duration_s', float(end - start), float(target_end - target_start), start,
                       line_index, note)
        is_hold = source['type'] == 3
        pgr_speed, rpe_speed = source['speed'], target['speed']
        pgr_factor = 1.0 if is_hold else pgr_speed
        target_floor = rpe.height(target_start)
        cuts = pgr.cuts | rpe.cuts
        approach_start = min(origin, start)
        approach_end = min(start, target_start)

        for left, right in partition(cuts, approach_start, approach_end):
            middle = (left + right) / 2
            source_event, target_event = pgr.at(middle), rpe.at(middle)
            if source_event is None:
                result.missing_pgr_intervals += 1
                continue
            for time, limit in ((left, 'right limit'), (right, 'left limit')):
                target_height = target_event.height(time) if target_event else rpe.height(time)
                result.observe('approach_speed', source_event.speed(time) * pgr_factor,
                               (target_event.speed(time) if target_event else 0.0) * rpe_speed / scale,
                               time, line_index, note, limit)
                result.observe('approach_height', (source['floorPosition'] - source_event.height(time))
                               * pgr_factor, (target_floor - target_height) * rpe_speed / scale,
                               time, line_index, note, limit)
            if target_event:
                record_extremum(result, source_event, target_event, left, right, source['floorPosition'],
                                target_floor, pgr_factor, rpe_speed / scale, line_index, note)

        source_floor = pgr.height(start)
        if source_floor is not None:
            row['head_at_hit'] = result.observe('head_at_hit', (source['floorPosition'] - source_floor)
                                                * pgr_factor, 0.0, start, line_index, note)
        if not is_hold:
            continue
        for name, bound in (('latest_note_start', latest_start), ('last_pgr_event_end', pgr.end)):
            if end > bound:
                result.hold_beyond[name].append(dict(line=line_index, note=note, end_s=float(end),
                                                     bound_s=float(bound)))
        row['hold_model'] = dict(pgr_json_speed=pgr_speed, pgr_effective_speed=1.0,
                                 rpe_note_speed=rpe_speed, native_geometry='unknown')
        source_end_floor = pgr.height(end)
        target_end_floor = rpe.height(target_end)
        if not legacy_hold_model and (
            source_floor is None or source_end_floor is None
            or any(pgr.at((left + right) / 2) is None
                   for left, right in partition(pgr.cuts, start, end))
        ):
            row['hold_model']['status'] = 'missing PGR speed coverage'
            continue

        def remaining(time):
            source_time = min(max(time, start), end)
            if legacy_hold_model:
                source_remaining = float(end - source_time) * pgr_speed
            else:
                source_remaining = source_end_floor - pgr.height(source_time)
            target_remaining = target_end_floor - rpe.height(min(max(time, target_start), target_end))
            return source_remaining, target_remaining * rpe_speed / scale

        row['hold_length'] = result.observe('hold_initial_length', *remaining(start), start, line_index, note)
        row['hold_at_pgr_end'] = result.observe('hold_end_position', *remaining(end), end, line_index, note)
        for time in sorted(set_between(cuts, min(start, target_start), max(end, target_end))
                           | {start, target_start, end, target_end}):
            result.observe('hold_remaining_length', *remaining(time), time, line_index, note)
        for left, right in partition(cuts | {start, target_start, end, target_end},
                                     min(start, target_start), max(end, target_end)):
            middle = (left + right) / 2
            target_event = rpe.at(middle) if target_start < middle < target_end else None
            source_speed = 0.0
            if start < middle < end:
                source_speed = pgr_speed if legacy_hold_model else pgr.at(middle).first
            left_speed = target_event.speed(left) * rpe_speed / scale if target_event else 0.0
            right_speed = target_event.speed(right) * rpe_speed / scale if target_event else 0.0
            extremum = crossing(left, right, left_speed - source_speed, right_speed - source_speed)
            if extremum is not None:
                result.observe('hold_remaining_length', *remaining(extremum), extremum, line_index, note)
            result.observe('hold_tail_speed', source_speed, left_speed, left, line_index, note, 'right limit')
            if target_event:
                result.observe('hold_tail_speed', source_speed, right_speed, right, line_index, note, 'left limit')


def set_between(cuts, start, end):
    return {time for time in cuts if start < time < end}


def partition(cuts, start, end):
    if start >= end:
        return
    points = [start, *sorted(set_between(cuts, start, end)), end]
    yield from zip(points, points[1:])


def record_extremum(result, source, target, left, right, source_floor, target_floor,
                    source_factor, target_factor, line, note):
    left_speed = source.speed(left) * source_factor - target.speed(left) * target_factor
    right_speed = source.speed(right) * source_factor - target.speed(right) * target_factor
    time = crossing(left, right, left_speed, right_speed)
    if time is not None:
        result.observe('approach_height', (source_floor - source.height(time)) * source_factor,
                       (target_floor - target.height(time)) * target_factor, time, line, note)


def crossing(left, right, left_speed, right_speed):
    if left_speed * right_speed < 0:
        return left + (right - left) * number(left_speed / (left_speed - right_speed))
    return None


def audit(source, target, *, scale=SPEED_SCALE, tolerance=1e-8, legacy_hold_model=False):
    if not math.isfinite(scale) or scale <= 0 or not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError('Expected positive finite scale and nonnegative finite tolerance')
    bpm_events = target['BPMList']
    if len(bpm_events) != 1 or rpe_beat(bpm_events[0]['startTime']) != 0:
        raise ValueError('The diagnostic expects a single RPE BPM at beat zero')
    seconds_per_beat = 60 / number(bpm_events[0]['bpm'])

    def beat(value):
        return rpe_beat(value) * seconds_per_beat

    source_lines, target_lines = source['judgeLineList'], target['judgeLineList']
    if len(source_lines) != len(target_lines):
        raise ValueError('Judge line counts differ')
    result = Result(tolerance)
    for line_index, (source_line, target_line) in enumerate(zip(source_lines, target_lines)):
        seconds_per_tick = Fraction(15, 8) / number(source_line['bpm'])

        def tick(value):
            return number(value) * seconds_per_tick

        layers = [layer for layer in target_line['eventLayers'] if layer and layer.get('speedEvents')]
        if len(layers) > 1:
            raise ValueError(f'Expected at most one RPE speed layer on line {line_index}')
        pgr = Timeline([Event(tick(event['startTime']), tick(event['endTime']), event['value'],
                              event['value'], event.get('floorPosition')) for event in source_line['speedEvents']])
        rpe = Timeline([Event(beat(event['startTime']), beat(event['endTime']), event['start'], event['end'])
                        for layer in layers for event in layer['speedEvents']], integrate=True)
        result.lines.append(dict(line=line_index, pgr=event_summary(pgr), rpe=event_summary(rpe)))
        if not pgr.usable or not rpe.usable:
            result.skipped_lines.append(line_index)
            continue
        cuts = pgr.cuts | rpe.cuts
        for left, right in partition(cuts, min(cuts, default=0), max(cuts, default=0)):
            source_event, target_event = pgr.at((left + right) / 2), rpe.at((left + right) / 2)
            for time, limit in ((left, 'right limit'), (right, 'left limit')):
                result.observe('line_speed', source_event.speed(time) if source_event else 0.0,
                               target_event.speed(time) / scale if target_event else 0.0,
                               time, line_index, limit=limit)
        compare_notes(result, line_index, source_line, target_line, pgr, rpe, tick, beat, scale,
                    min(0, min(cuts, default=0)), legacy_hold_model)
    return dict(model='local comparison model, Phira parser semantics and native max_time unavailable',
                hold_geometry_model='historical fixed JSON speed' if legacy_hold_model
                else 'line integral comparison with unit PGR note speed; native geometry unknown',
                scale=scale, tolerance=tolerance, metrics=result.metrics, lines=result.lines,
                notes=result.notes, skipped_lines=result.skipped_lines, hold_beyond=result.hold_beyond,
                missing_pgr_note_intervals=result.missing_pgr_intervals)


def main():
    parser = argparse.ArgumentParser(description='Audit the local DS AT conversion model')
    parser.add_argument('--pgr', type=Path, default=SOURCE)
    parser.add_argument('--rpe', type=Path, default=OUTPUT / 'DS_AT.rpe.json')
    parser.add_argument('--scale', type=float, default=SPEED_SCALE)
    parser.add_argument('--tolerance', type=float, default=1e-8)
    parser.add_argument('--details', action='store_true', help='include individually paired notes')
    parser.add_argument('--legacy-hold-model', action='store_true',
                        help='reproduce the historical fixed JSON speed comparison')
    args = parser.parse_args()
    try:
        result = audit(local_chart(args.pgr), local_chart(args.rpe), scale=args.scale,
                       tolerance=args.tolerance, legacy_hold_model=args.legacy_hold_model)
    except (OSError, ValueError, KeyError, ZeroDivisionError) as error:
        parser.exit(2, f'{error}\n')
    notes = result.pop('notes')
    result['note_count'] = len(notes)
    if args.details:
        result['notes'] = notes
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()