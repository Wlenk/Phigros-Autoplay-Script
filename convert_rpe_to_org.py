import argparse
import json
import math
import os
import sys
from bisect import bisect_right
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from convert_ds_at_to_rpe import NOTE_TYPES, NOTE_X_SCALE, SPEED_SCALE, local_source


ORG_TYPES = {target: source for source, target in NOTE_TYPES.items()}
CHANNELS = ('moveXEvents', 'moveYEvents', 'rotateEvents', 'alphaEvents', 'speedEvents')
DEFAULTS = (0, 0, 0, 255, 0)
NOTE_FIELDS = {'type', 'startTime', 'endTime', 'above', 'positionX', 'speed',
               'alpha', 'size', 'visibleTime', 'yOffset', 'isFake'}
EVENT_FIELDS = {'startTime', 'endTime', 'start', 'end', 'linkgroup', 'easingType',
                'easingLeft', 'easingRight', 'bezier', 'bezierPoints'}


class ConversionError(ValueError):
    pass


class UnsupportedVersion(ConversionError):
    pass


def require(condition, path, reason):
    if not condition:
        raise ConversionError(f'{path}: {reason}')


def check_fields(data, allowed, path):
    unknown = data.keys() - allowed
    require(not unknown, path, f'unmapped fields: {", ".join(sorted(unknown))}')


def number(value, path):
    require(type(value) in (int, float) and math.isfinite(value), path, 'expected a finite number')
    return value


def beat(value, path):
    require(isinstance(value, (list, tuple)) and len(value) == 3
            and all(type(part) is int for part in value) and value[2] > 0,
            path, 'expected a beat triple with a positive denominator')
    return Fraction(value[0]) + Fraction(value[1], value[2])


@dataclass(frozen=True)
class TempoMap:
    beats: tuple
    bpms: tuple
    ticks: tuple

    @classmethod
    def parse(cls, events):
        beats, bpms, ticks = [], [], []
        for index, event in enumerate(events):
            path = f'BPMList/{index}'
            check_fields(event, {'bpm', 'startTime'}, path)
            at = beat(event['startTime'], path)
            bpm = Fraction(str(number(event['bpm'], path)))
            require(bpm > 0 and (at > beats[-1] if beats else at == 0), path,
                    'expected positive BPM and strictly increasing beats starting at zero')
            ticks.append(ticks[-1] + (at - beats[-1]) * 32 * bpms[0] / bpms[-1] if beats else Fraction(0))
            beats.append(at)
            bpms.append(bpm)
        require(bool(beats), 'BPMList', 'empty tempo map')
        return cls(tuple(beats), tuple(bpms), tuple(ticks))

    def tick(self, at):
        index = max(0, bisect_right(self.beats, at) - 1)
        return float(self.ticks[index] + (at - self.beats[index]) * 32 * self.bpms[0] / self.bpms[index])


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    first: float
    last: float

    def value(self, time):
        if time >= self.end:
            return self.last
        return self.first + (self.last - self.first) * (time - self.start) / (self.end - self.start)


@dataclass(frozen=True)
class Track:
    segments: tuple
    starts: tuple
    default: float

    def value(self, time, after):
        index = bisect_right(self.starts, time if after else math.nextafter(time, -math.inf)) - 1
        return self.segments[index].value(time) if index >= 0 else self.default

    def bounds(self):
        return {time for segment in self.segments for time in (segment.start, segment.end)}


@dataclass(frozen=True)
class NoteIR:
    kind: int
    above: bool
    start: float
    end: float
    x: float
    speed: float
    visual: dict


@dataclass(frozen=True)
class LineIR:
    parent: int
    layers: tuple
    notes: tuple

    def bounds(self, channels):
        return {bound for layer in self.layers for index in channels for bound in layer[index].bounds()}

    def value(self, channel, time, after):
        active = [layer[channel] for layer in self.layers if layer[channel].segments]
        return sum(track.value(time, after) for track in active) if active else DEFAULTS[channel]


@dataclass(frozen=True)
class ChartIR:
    tempo: TempoMap
    offset: float
    lines: tuple
    notices: tuple


def parse_track(events, tempo, channel, path, notices):
    segments = []
    previous_end = None
    for index, event in enumerate(events or ()):
        address = f'{path}/{index}'
        check_fields(event, EVENT_FIELDS, address)
        start_beat = beat(event['startTime'], address)
        end_beat = beat(event['endTime'], address)
        start, end = tempo.tick(start_beat), tempo.tick(end_beat)
        first, last = (number(event[key], address) for key in ('start', 'end'))
        require(start <= end and (previous_end is None or start >= previous_end), address,
                'events must be ordered and non-overlapping')
        previous_end = end
        if channel == 4 and start == end:
            notices.append(f'{address}: zero-duration speed event has zero integral; ORG omits the point value')
            continue
        require(first == last or (event.get('easingType', 1) == 1 and event.get('bezier', 0) == 0),
                address, 'nonlinear event cannot be represented by ORG linear events')
        require(start < end or first == last, address, 'zero-duration transition is ambiguous')
        if first == last:
            segments.append(Segment(start, end, first, last))
            continue
        points = [(start, first), *((tempo.tick(at), first + (last - first) * float(
            (at - start_beat) / (end_beat - start_beat)))
            for at in tempo.beats if start_beat < at < end_beat), (end, last)]
        segments.extend(Segment(left, right, left_value, right_value)
                        for (left, left_value), (right, right_value) in zip(points, points[1:]))
    default = segments[0].first if segments else DEFAULTS[channel]
    return Track(tuple(segments), tuple(segment.start for segment in segments), default)


def parse_note(note, tempo, path):
    check_fields(note, NOTE_FIELDS, path)
    kind, side = note['type'], note['above']
    require(type(kind) is int and kind in ORG_TYPES, path, f'unsupported note type {kind!r}')
    require(type(side) is int and side in (1, 2), path, f'unsupported note side {side!r}')
    require(note.get('isFake', 0) == 0, path, 'fake notes have no ORG autoplay representation')
    require(note.get('yOffset', 0) == 0, path, 'nonzero note yOffset has no ORG representation')
    start = tempo.tick(beat(note['startTime'], path))
    end = tempo.tick(beat(note['endTime'], path))
    require(end > start if kind == 2 else end == start, path, 'invalid note duration')
    visual = {key: note[key] for key in ('alpha', 'size', 'visibleTime') if key in note}
    return NoteIR(ORG_TYPES[kind], side == 1, start, end, number(note['positionX'], path),
                  number(note['speed'], path), visual)


def parse_rpe(chart):
    meta = chart.get('META') or {}
    version = meta.get('RPEVersion')
    if type(version) is not int or version != 160:
        raise UnsupportedVersion(f'expected RPEVersion 160, got {version!r}')
    check_fields(chart, {'META', 'BPMList', 'judgeLineList', 'judgeLineGroup', 'chartTime',
                         'multiScale', 'multiLineString', 'camera', 'cameraEvents'}, '/')
    tempo = TempoMap.parse(chart['BPMList'])
    notices = []
    if len(tempo.beats) > 1:
        notices.append('BPMList: tempo changes encoded in event and note times using a constant ORG BPM')
    lines = []
    for index, line in enumerate(chart['judgeLineList']):
        path = f'judgeLineList/{index}'
        check_fields(line, {'father', 'eventLayers', 'notes', 'numOfNotes', 'bpmfactor', 'anchor',
                            'posControl', 'yControl', 'skewControl', 'alphaControl', 'sizeControl',
                            'Group', 'Name', 'Texture', 'extended', 'isCover', 'isGif', 'zOrder'}, path)
        require(line.get('bpmfactor', 1) == 1, path + '/bpmfactor', 'non-unit factor is unsupported')
        require(line.get('anchor', [0.5, 0.5]) == [0.5, 0.5], path + '/anchor', 'nondefault anchor')
        extended = line.get('extended') or {}
        check_fields(extended, {'colorEvents', 'textEvents', 'paintEvents', 'gifEvents', 'inclineEvents',
                                'scaleXEvents', 'scaleYEvents'}, path + '/extended')
        for field, neutral in (('inclineEvents', 0), ('scaleXEvents', 1), ('scaleYEvents', 1)):
            require(all(event['start'] == event['end'] == neutral for event in extended.get(field) or ()),
                    f'{path}/extended/{field}', 'cannot preserve geometry in ORG')
        for field, key, neutral in (('posControl', 'pos', 1), ('yControl', 'y', 1), ('skewControl', 'skew', 0)):
            require(all(control.get(key) == neutral for control in line.get(field) or ()),
                    f'{path}/{field}', 'non-neutral note geometry control')
        parent = line.get('father', -1)
        require(type(parent) is int and -1 <= parent < len(chart['judgeLineList']), path + '/father',
                'invalid parent index')
        layers = []
        for layer_index, layer in enumerate(line['eventLayers']):
            if layer is None:
                continue
            address = f'{path}/eventLayers/{layer_index}'
            check_fields(layer, set(CHANNELS), address)
            layers.append(tuple(parse_track(layer.get(name), tempo, channel, f'{address}/{name}', notices)
                                for channel, name in enumerate(CHANNELS)))
        notes = tuple(parse_note(note, tempo, f'{path}/notes/{note_index}')
                      for note_index, note in enumerate(line.get('notes') or ()))
        lines.append(LineIR(parent, tuple(layers), notes))
    visual_fields = {key for line in lines for note in line.notes for key in note.visual}
    if visual_fields:
        notices.append(f'notes: omitted visual fields: {", ".join(sorted(visual_fields))}')
    return ChartIR(tempo, number(meta.get('offset', 0), 'META/offset') / 1000, tuple(lines), tuple(notices))


def ancestry(lines, index):
    chain = []
    parent = index
    while parent != -1:
        require(parent not in chain, f'judgeLineList/{index}/father', 'parent cycle')
        chain.append(parent)
        parent = lines[parent].parent
    return tuple(lines[parent] for parent in reversed(chain))


def endpoints(bounds):
    ordered = sorted(bounds)
    return zip(ordered, ordered[1:])


def transform(chain, time, after):
    world_x = world_y = angle = 0.0
    for line in chain:
        local_x, local_y, rotation = (line.value(index, time, after) for index in range(3))
        radians = math.radians(angle)
        world_x += local_x * math.cos(radians) + local_y * math.sin(radians)
        world_y += -local_x * math.sin(radians) + local_y * math.cos(radians)
        angle += rotation
    return world_x / 1350 + 0.5, world_y / 900 + 0.5, -angle


def span(start, end, first, last):
    return dict(startTime=start, endTime=end, start=first, end=last, start2=0, end2=0)


def inclusive_spans(bounds, value, path):
    ordered = sorted(bounds)
    for index, (start, end) in enumerate(zip(ordered, ordered[1:]), 1):
        first, last = value(start, True), value(end, False)
        if index < len(ordered) - 1 and last != value(end, True):
            end = math.nextafter(end, -math.inf)
            require(start < end, path, f'event jump too close to preceding boundary at tick {start}')
            last = value(end, True)
        yield start, end, first, last


def geometry(chain, horizon, path):
    moves, angles = [], []
    bounds = horizon | set().union(*(line.bounds(range(3)) for line in chain))
    for start, end in endpoints(bounds):
        parent_turn = 0.0
        for line in chain:
            if parent_turn:
                require(all(line.value(channel, time, after) == 0 for channel in (0, 1)
                            for time, after in ((start, True), (end, False))), path + '/father',
                        f'rotating parent with nonzero child position on ticks [{start}, {end}] creates a curve')
            parent_turn += line.value(2, end, False) - line.value(2, start, True)
    for start, end, first, last in inclusive_spans(bounds, lambda time, after: transform(chain, time, after), path):
        moves.append(dict(span(start, end, first[0], last[0]), start2=first[1], end2=last[1]))
        angles.append(span(start, end, first[2], last[2]))
    return moves, angles


def emit_line(line, chain, bpm, path):
    bounds = line.bounds(range(len(CHANNELS)))
    times = bounds | {time for note in line.notes for time in (note.start, note.end)} | {0.0}
    horizon = {min(times), max(times) + 1}
    moves, angles = geometry(chain, horizon, path)
    alpha, speeds, floors = [], [], []
    for start, end, first, last in inclusive_spans(horizon | line.bounds((3,)),
                                                   lambda time, after: line.value(3, time, after),
                                                   path + '/alphaEvents'):
        alpha.append(span(start, end, first / 255, last / 255))
    floor = 0.0
    for start, end in endpoints(horizon | line.bounds((4,)) | {0.0}):
        first, last = line.value(4, start, True), line.value(4, end, False)
        require(first == last, path + '/speedEvents',
                f'linear speed ramp on ticks [{start}, {end}] has no exact ORG integral')
        speed = first / SPEED_SCALE
        floors.append(start)
        speeds.append(dict(startTime=start, endTime=end, value=speed, floorPosition=floor))
        floor += (end - start) * 1.875 / bpm * speed
    origin = speeds[bisect_right(floors, 0) - 1]['floorPosition']
    for speed in speeds:
        speed['floorPosition'] -= origin
    above, below = [], []
    for note in line.notes:
        event = speeds[bisect_right(floors, note.start) - 1]
        height = event['floorPosition'] + (note.start - event['startTime']) * 1.875 / bpm * event['value']
        (above if note.above else below).append(dict(type=note.kind, time=note.start,
                                                    holdTime=note.end - note.start, positionX=note.x / NOTE_X_SCALE,
                                                    floorPosition=height, speed=note.speed))
    return dict(bpm=bpm, notesAbove=above, notesBelow=below, numOfNotes=len(line.notes),
                numOfNotesAbove=len(above), numOfNotesBelow=len(below), speedEvents=speeds,
                judgeLineMoveEvents=moves, judgeLineRotateEvents=angles, judgeLineDisappearEvents=alpha)


def convert(chart):
    ir = parse_rpe(chart)
    bpm = float(ir.tempo.bpms[0])
    lines = [emit_line(line, ancestry(ir.lines, index), bpm, f'judgeLineList/{index}')
             for index, line in enumerate(ir.lines)]
    return dict(formatVersion=3, offset=ir.offset, numOfNotes=sum(line['numOfNotes'] for line in lines),
                judgeLineList=lines), ir.notices


def require_resident_directory(directory):
    for entry in (*reversed(directory.parents), directory):
        info = entry.lstat()
        require(not entry.is_symlink() and not entry.name.endswith('.icloud')
                and not (getattr(info, 'st_flags', 0) & 0x40000000), str(entry), 'not a resident directory')


def convert_file(source, output):
    output = output.absolute()
    require('..' not in output.parts and not output.name.endswith('.icloud'), str(output), 'invalid output path')
    require_resident_directory(output.parent)
    if os.path.lexists(output):
        raise FileExistsError(output)
    chart, notices = convert(json.loads(local_source(source.absolute())))
    payload = json.dumps(chart, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    with TemporaryDirectory(dir=output.parent) as directory:
        staged = Path(directory) / output.name
        staged.write_text(payload + '\n', encoding='utf-8')
        os.link(staged, output)
    return notices


def main():
    parser = argparse.ArgumentParser(description='Convert a resident RPE 160 chart to ORG v3.')
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        notices = convert_file(args.source, args.output)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as error:
        parser.exit(2, f'{type(error).__name__}: {error}\n')
    for notice in notices:
        print(notice, file=sys.stderr)


if __name__ == '__main__':
    main()