import argparse
import hashlib
import json
import math
import os
from fractions import Fraction
from functools import lru_cache
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'Assets/Tracks/DesultorySignals.technoplanet.0/Chart_AT.json'
OUTPUT = ROOT / 'Admissions/20261123'
NOTE_TYPES = {1: 1, 2: 4, 3: 2, 4: 3}
NOTE_X_SCALE = 72 * 1350 / 1280
SPEED_SCALE = 4.5


def local_source(path: Path) -> bytes:
    for entry in (*reversed(path.parents), path):
        info = entry.lstat()
        if (entry.is_symlink() or entry.name.endswith('.icloud')
                or getattr(info, 'st_flags', 0) & 0x40000000):
            raise ValueError(f'Not a resident local path: {entry}')
    return path.read_bytes()


@lru_cache(maxsize=32768)
def beat(tick: float) -> tuple[int, int, int]:
    value = (Fraction(str(tick)) / 32).limit_denominator(1_000_000)
    whole, remainder = divmod(value.numerator, value.denominator)
    return whole, remainder, value.denominator


def event(source, start, end, *, speed=False):
    result = dict(startTime=beat(source['startTime']), endTime=beat(source['endTime']),
                  start=start, end=end, linkgroup=0)
    if not speed:
        result.update(easingType=1, easingLeft=0.0, easingRight=1.0,
                      bezier=0, bezierPoints=[0, 0, 0, 0])
    return result


def preserve_extra(source, known, extras, location):
    fields = {key: value for key, value in source.items() if key not in known}
    if fields:
        extras[location] = fields


def alpha_events(raw):
    start, end = raw['start'], raw['end']
    points = [(0, start), (1, end)]
    if start != end:
        points.extend(((limit - start) / (end - start), limit)
                      for limit in (0, 1) if min(start, end) < limit < max(start, end))
    points.sort()
    duration = raw['endTime'] - raw['startTime']
    times = [raw['startTime'], *(raw['startTime'] + duration * ratio
                               for ratio, _ in points[1:-1]), raw['endTime']]
    for index, ((_, left), (_, right)) in enumerate(zip(points, points[1:])):
        yield event(dict(startTime=times[index], endTime=times[index + 1]),
                    255 * min(1, max(0, left)), 255 * min(1, max(0, right)))


def convert(source, song, background):
    if source['formatVersion'] != 3:
        raise ValueError('Only official formatVersion 3 is supported')
    bpms = {line['bpm'] for line in source['judgeLineList']}
    if len(bpms) != 1 or not all(math.isfinite(bpm) and bpm > 0 for bpm in bpms):
        raise ValueError('Expected one shared positive, finite line BPM')
    bpm = bpms.pop()
    extras = {}
    audit = dict(sourceFields=extras, noteFloorPositions=[], instantaneousSpeedEvents=[],
                 alphaAdjustments=[])
    preserve_extra(source, {'formatVersion', 'offset', 'judgeLineList'}, extras, '/')
    lines = []
    chart = dict(META=dict(RPEVersion=160, name='Desultory Signals', composer='technoplanet',
                           charter='Phigros (official chart)', level='AT', song=song,
                           background=background, offset=round(source['offset'] * 1000)),
                 BPMList=[dict(startTime=(0, 0, 1), bpm=bpm)], judgeLineList=lines,
                 judgeLineGroup=['Default'], multiScale=1.0, multiLineString='0:0')
    for index, line in enumerate(source['judgeLineList']):
        location = f'/judgeLineList/{index}'
        preserve_extra(line, {'bpm', 'notesAbove', 'notesBelow', 'speedEvents',
                              'judgeLineMoveEvents', 'judgeLineRotateEvents',
                              'judgeLineDisappearEvents'}, extras, location)
        layer = dict(moveXEvents=[], moveYEvents=[], rotateEvents=[], alphaEvents=[], speedEvents=[])
        notes = []
        for side, key in enumerate(('notesAbove', 'notesBelow'), 1):
            for number, note in enumerate(line[key]):
                typ, hold, time = note['type'], note['holdTime'], note['time']
                if (typ == 3 and hold <= 0) or (typ != 3 and hold != 0):
                    raise ValueError(f'Unexpected holdTime at {location}/{key}/{number}')
                preserve_extra(note, {'type', 'holdTime', 'time', 'positionX', 'speed',
                                      'floorPosition'}, extras, f'{location}/{key}/{number}')
                audit['noteFloorPositions'].append([index, key, number, note['floorPosition']])
                notes.append(dict(type=NOTE_TYPES[typ], startTime=beat(time),
                                  endTime=beat(time + hold), above=side, alpha=255, isFake=0,
                                  positionX=note['positionX'] * NOTE_X_SCALE,
                                  size=1.0, speed=1.0 if typ == 3 else note['speed'],
                                  visibleTime=999999.0, yOffset=0.0))
        notes.sort(key=lambda note: Fraction(note['startTime'][0]) +
                   Fraction(*note['startTime'][1:]))
        for key in ('judgeLineMoveEvents', 'judgeLineRotateEvents',
                    'judgeLineDisappearEvents', 'speedEvents'):
            previous_end = None
            for number, raw in enumerate(line[key]):
                start, end = raw['startTime'], raw['endTime']
                address = f'{location}/{key}/{number}'
                if end < start or (previous_end is not None and start != previous_end):
                    raise ValueError(f'Unsupported event interval at {address}')
                previous_end = end
                known = {'startTime', 'endTime'}
                if key == 'speedEvents':
                    known.add('value')
                    if start == end:
                        audit['instantaneousSpeedEvents'].append([address, raw])
                        speed = raw['value'] * SPEED_SCALE
                        layer['speedEvents'].append(event(raw, speed, speed, speed=True))
                    else:
                        speed = raw['value'] * SPEED_SCALE
                        layer['speedEvents'].append(event(raw, speed, speed, speed=True))
                else:
                    known.update(('start', 'end'))
                    if start == end:
                        raise ValueError(f'Zero-length animation at {address}')
                    if key == 'judgeLineMoveEvents':
                        known.update(('start2', 'end2'))
                        layer['moveXEvents'].append(event(raw, (raw['start'] - 0.5) * 1350,
                                                         (raw['end'] - 0.5) * 1350))
                        layer['moveYEvents'].append(event(raw, (raw['start2'] - 0.5) * 900,
                                                         (raw['end2'] - 0.5) * 900))
                    elif key == 'judgeLineRotateEvents':
                        layer['rotateEvents'].append(event(raw, -raw['start'], -raw['end']))
                    else:
                        if any(not 0 <= raw[key] <= 1 for key in ('start', 'end')):
                            audit['alphaAdjustments'].append([address, raw])
                        layer['alphaEvents'].extend(alpha_events(raw))
                preserve_extra(raw, known, extras, address)
        lines.append(dict(Group=0, Name=f'Line {index}', Texture='line.png', anchor=[0.5, 0.5],
                          bpmfactor=1.0, eventLayers=[layer], extended={}, father=-1, isCover=1,
                          isGif=False, notes=notes, numOfNotes=len(notes), zOrder=0))
    return chart, audit


def main():
    parser = argparse.ArgumentParser(description=__doc__ or 'Convert local DS AT v3 to RPE.')
    parser.add_argument('--song', default='DesultorySignals.ogg', help='Package audio filename')
    parser.add_argument('--background', default='DesultorySignals.jpg', help='Package image filename')
    args = parser.parse_args()
    for name in (args.song, args.background):
        if not name or name in {'.', '..'} or '/' in name or '\\' in name:
            parser.error('Media references must be package basenames')
    original = local_source(SOURCE)
    chart, audit = convert(json.loads(original), args.song, args.background)
    audit['sourceSHA256'] = hashlib.sha256(original).hexdigest()
    if OUTPUT.parent.is_symlink() or OUTPUT.is_symlink():
        raise ValueError('Refusing a symlinked output directory')
    OUTPUT.mkdir(exist_ok=True)
    for name, data in (('DS_AT.rpe.json', chart), ('DS_AT.unmapped.json', audit)):
        destination = OUTPUT / name
        temporary = destination.with_suffix('.tmp')
        with temporary.open('x', encoding='utf-8') as stream:
            json.dump(data, stream, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
            stream.write('\n')
        os.replace(temporary, destination)
    print(f"{len(chart['judgeLineList'])} lines, "
          f"{sum(line['numOfNotes'] for line in chart['judgeLineList'])} notes")
    print(f"Sidecar: {len(audit['sourceFields'])} locations with extra fields, "
          f"{len(audit['instantaneousSpeedEvents'])} instantaneous speed events, "
          f"{len(audit['alphaAdjustments'])} clipped alpha events")


if __name__ == '__main__':
    main()