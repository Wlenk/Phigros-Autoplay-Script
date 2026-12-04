import argparse
import json
import math
import sys
from fractions import Fraction
from pathlib import Path

from convert_ds_at_to_rpe import NOTE_X_SCALE, SPEED_SCALE, local_source
from convert_rpe_to_org import (ChartIR, ConversionError, LineIR, NoteIR, Segment,
                                TempoMap, Track, ancestry, emit_line, require)


def easing(kind, x):
    require(0 <= kind <= 31, 'easing', f'unknown easing {kind}')
    if kind < 2:
        return x
    names = {2: ('sine', 'in'), 3: ('sine', 'out'), 4: ('sine', 'inout'),
             5: ('quad', 'in'), 6: ('quad', 'out'), 7: ('quad', 'inout'),
             8: ('cubic', 'in'), 9: ('cubic', 'out'), 10: ('cubic', 'inout'),
             11: ('quart', 'in'), 12: ('quart', 'out'), 13: ('quart', 'inout'),
             14: ('quint', 'in'), 15: ('quint', 'out'), 16: ('quint', 'inout'),
             17: ('expo', 'in'), 18: ('expo', 'out'), 19: ('expo', 'inout'),
             20: ('circ', 'in'), 21: ('circ', 'out'), 22: ('circ', 'inout'),
             23: ('back', 'in'), 24: ('back', 'out'), 25: ('back', 'inout'),
             26: ('elastic', 'in'), 27: ('elastic', 'out'), 28: ('elastic', 'inout'),
             29: ('bounce', 'in'), 30: ('bounce', 'out'), 31: ('bounce', 'inout')}
    require(kind in names, 'easing', f'unsupported Phira easing {kind}; supported ids are 0-31')
    name, direction = names[kind]
    def inside(value):
        if name == 'sine':
            return 1 - math.cos(value * math.pi / 2)
        if name in ('quad', 'cubic', 'quart', 'quint'):
            return value ** {'quad': 2, 'cubic': 3, 'quart': 4, 'quint': 5}[name]
        if name == 'expo':
            return 0 if value == 0 else 2 ** (10 * value - 10)
        if name == 'circ':
            return 1 - math.sqrt(max(0, 1 - value * value))
        if name == 'back':
            return 2.70158 * value ** 3 - 1.70158 * value ** 2
        if name == 'elastic':
            return value if value in (0, 1) else -2 ** (10 * value - 10) * math.sin((value * 10 - 10.75) * 2 * math.pi / 3)
        value = 1 - value
        if value < 1 / 2.75:
            result = 7.5625 * value * value
        elif value < 2 / 2.75:
            value -= 1.5 / 2.75
            result = 7.5625 * value * value + .75
        elif value < 2.5 / 2.75:
            value -= 2.25 / 2.75
            result = 7.5625 * value * value + .9375
        else:
            value -= 2.625 / 2.75
            result = 7.5625 * value * value + .984375
        return 1 - result
    if direction == 'in':
        return inside(x)
    if direction == 'out':
        return 1 - inside(1 - x)
    return inside(2 * x) / 2 if x < .5 else 1 - inside(2 - 2 * x) / 2


def convert(source):
    rows = [(index, line.split()) for index, line in enumerate(source.splitlines(), 1) if line.strip()]
    require(bool(rows) and len(rows[0][1]) == 1, 'offset', 'expected one offset value')
    offset = float(rows.pop(0)[1][0]) / 1000 - .15
    require(math.isfinite(offset), 'offset', 'expected finite value')
    bpms = []
    raw_lines = {}
    last_note = None
    notices = ['offset: Phira convention subtracts 150 ms',
               'curved events: piecewise linear approximation at 1/64 beat intervals',
               'line speed scaling uses Phira HEIGHT_RATIO = 0.83175']
    for line_number, tokens in rows:
        path = f'line {line_number}'
        command = tokens[0]
        try:
            if command == 'bp':
                require(not raw_lines and len(tokens) == 3, path, 'BPM must precede chart commands')
                bpms.append((Fraction(tokens[1]), Fraction(tokens[2])))
                continue
            if command in ('#', '&'):
                require(last_note is not None and len(tokens) == 2, path, 'orphan or malformed modifier')
                value = float(tokens[1])
                require(math.isfinite(value), path, 'non-finite modifier')
                if command == '#':
                    last_note['speed'] = value
                elif value != 1:
                    notices.append(f'{path}: note size {value} has no ORG representation')
                continue
            require(command in ('n1', 'n2', 'n3', 'n4', 'cv', 'cp', 'cd', 'ca', 'cm', 'cr', 'cf'), path, f'unknown command {command}')
            expected = {'n1': 6, 'n2': 7, 'n3': 6, 'n4': 6, 'cv': 4, 'cp': 5,
                        'cd': 4, 'ca': 4, 'cm': 7, 'cr': 6, 'cf': 5}[command]
            require(len(tokens) >= expected, path, 'missing parameters')
            line_id = int(tokens[1])
            require(line_id >= 0, path, 'negative line id')
            line = raw_lines.setdefault(line_id, {'notes': [], 'tracks': [[], [], [], [], []]})
            values = [float(value) for value in tokens[2:expected]]
            require(all(math.isfinite(value) for value in values), path, 'non-finite parameter')
            at = Fraction(tokens[2])
            if command.startswith('n'):
                end = Fraction(tokens[3]) if command == 'n2' else at
                pos = 2 if command == 'n2' else 1
                side, fake = values[pos + 1:pos + 3]
                require(side in (1, 2) and fake in (0, 1), path, 'invalid side or fake flag')
                require(end > at if command == 'n2' else True, path, 'invalid hold duration')
                last_note = dict(kind={'n1': 1, 'n2': 3, 'n3': 4, 'n4': 2}[command],
                                 at=at, end=end, x=values[pos], above=side == 1, speed=1, fake=fake)
                line['notes'].append(last_note)
                extra = tokens[expected:]
                require(len(extra) % 2 == 0, path, 'malformed note modifiers')
                for modifier, value in zip(extra[::2], extra[1::2]):
                    require(modifier in ('#', '&'), path, f'unknown modifier {modifier}')
                    value = float(value)
                    require(math.isfinite(value), path, 'non-finite modifier')
                    if modifier == '#':
                        last_note['speed'] = value
                    elif value != 1:
                        notices.append(f'{path}: note size {value} has no ORG representation')
                if fake:
                    notices.append(f'{path}: fake note omitted because ORG cannot represent fake notes')
                continue
            require(len(tokens) == expected, path, 'unexpected extra parameters')
            tracks = line['tracks']
            if command == 'cv':
                tracks[4].append((at, at, values[1] / 5.85 * .83175 * SPEED_SCALE, 1, path))
            else:
                end = Fraction(tokens[3]) if command in ('cm', 'cr', 'cf') else at
                require(end >= at, path, 'event ends before it starts')
                if command in ('cp', 'cm'):
                    pos = 2 if command == 'cm' else 1
                    tween = int(values[-1]) if command == 'cm' else 1
                    if command == 'cm':
                        require(values[-1] == tween, path, 'non-integer easing')
                    tracks[0].append((at, end, (values[pos] / 2048 - .5) * 1350, tween, path))
                    tracks[1].append((at, end, (values[pos + 1] / 1400 - .5) * 900, tween, path))
                else:
                    pos = 2 if command in ('cr', 'cf') else 1
                    tween = int(values[-1]) if command == 'cr' else 1
                    if command == 'cr':
                        require(values[-1] == tween, path, 'non-integer easing')
                    channel = 2 if command in ('cd', 'cr') else 3
                    value = values[pos]
                    require(channel != 3 or value >= 0, path, 'negative alpha extension cannot be represented by ORG')
                    tracks[channel].append((at, end, value, tween, path))
        except (ValueError, IndexError, ZeroDivisionError) as error:
            raise ConversionError(f'{path}: {error}') from error
    require(bool(bpms), 'BPM', 'missing BPM')
    tempo = TempoMap.parse([{'startTime': [beat.numerator // beat.denominator,
                                           beat.numerator % beat.denominator, beat.denominator],
                             'bpm': float(bpm)} for beat, bpm in bpms])
    lines = []
    for line_id in range(max(raw_lines, default=-1) + 1):
        raw = raw_lines.get(line_id, {'notes': [], 'tracks': [[], [], [], [], []]})
        tracks = []
        for channel, events in enumerate(raw['tracks']):
            events.sort(key=lambda event: (event[1], event[0]))
            segments = []
            current = (0, 0, 0, 255, 0)[channel]
            previous_end = None
            for start, end, target, tween, path in events:
                if previous_end is not None and start < previous_end:
                    notices.append(f'{path}: overlapping event start clipped to previous end')
                    start = previous_end
                if start == end:
                    segments.append(Segment(tempo.tick(start), tempo.tick(end), target, target))
                else:
                    require(channel != 4, path, 'speed ramp unsupported')
                    steps = max(1, math.ceil(float(end - start) * 64)) if tween not in (0, 1) else 1
                    boundaries = {start + (end - start) * Fraction(index, steps) for index in range(steps + 1)}
                    boundaries.update(beat for beat in tempo.beats if start < beat < end)
                    points = sorted(boundaries)
                    for left, right in zip(points, points[1:]):
                        start_tick, end_tick = tempo.tick(start), tempo.tick(end)
                        first = current + (target - current) * easing(tween, (tempo.tick(left) - start_tick) / (end_tick - start_tick))
                        last = current + (target - current) * easing(tween, (tempo.tick(right) - start_tick) / (end_tick - start_tick))
                        segments.append(Segment(tempo.tick(left), tempo.tick(right), first, last))
                current, previous_end = target, end
            default = segments[0].first if segments and channel != 4 else (0, 0, 0, 255, 0)[channel]
            tracks.append(Track(tuple(segments), tuple(segment.start for segment in segments), default))
        notes = tuple(NoteIR(note['kind'], note['above'], tempo.tick(note['at']), tempo.tick(note['end']),
                             note['x'] / 1024 / (2 * 9 / 160) * NOTE_X_SCALE, note['speed'], {})
                      for note in raw['notes'] if not note['fake'])
        lines.append(LineIR(-1, (tuple(tracks),), notes))
    ir = ChartIR(tempo, offset, tuple(lines), tuple(notices))
    bpm = float(tempo.bpms[0])
    output = [emit_line(line, ancestry(ir.lines, index), bpm, f'judgeLineList/{index}')
              for index, line in enumerate(ir.lines)]
    return dict(formatVersion=3, offset=offset, numOfNotes=sum(line['numOfNotes'] for line in output),
                judgeLineList=output), notices


def main():
    parser = argparse.ArgumentParser(description='Convert PEC to official JSON v3')
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        chart, notices = convert(local_source(args.source.absolute()).decode('utf-8-sig'))
        with args.output.open('x', encoding='utf-8') as output:
            json.dump(chart, output, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
            output.write('\n')
    except (OSError, ValueError, OverflowError) as error:
        parser.exit(2, f'{type(error).__name__}: {error}\n')
    for notice in notices:
        print(notice, file=sys.stderr)


if __name__ == '__main__':
    main()