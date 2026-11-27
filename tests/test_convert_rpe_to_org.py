import json
import math
import unittest
from collections import Counter

from chart import Chart
from convert_ds_at_to_rpe import OUTPUT, ROOT, SOURCE, local_source
from convert_rpe_to_org import UnsupportedVersion, convert, parse_rpe


class RpeToOrgTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = json.loads(local_source(OUTPUT / 'DS_AT.rpe.json'))
        cls.org, cls.notices = convert(cls.ds)
        cls.chart = Chart.from_dict(cls.org)

    def test_ds_round_trip_line_geometry(self):
        source = Chart.from_dict(json.loads(local_source(SOURCE)))
        for original, converted in zip(source.judge_lines, self.chart.judge_lines):
            for event in original.move_events:
                tick = (event.start_time + event.end_time) / 2
                for before, after in zip(original.pos(tick), converted.pos(tick)):
                    self.assertAlmostEqual(before, after, places=7)
            for event in original.rotate_events:
                tick = (event.start_time + event.end_time) / 2
                self.assertAlmostEqual(original.angle(tick), converted.angle(tick), places=7)

    def test_ds_round_trip_autoplay_notes(self):
        source = Chart.from_dict(json.loads(local_source(SOURCE)))
        self.assertEqual(self.org['formatVersion'], 3)
        self.assertAlmostEqual(self.chart.offset, source.offset, delta=0.0005)
        self.assertEqual(len(self.chart.judge_lines), 24)
        self.assertEqual(self.chart.notes_count, 2026)
        for original, converted in zip(source.judge_lines, self.chart.judge_lines):
            self.assertEqual(original.bpm, converted.bpm)
            for original_side, converted_side in ((original.notes_above, converted.notes_above),
                                                  (original.notes_below, converted.notes_below)):
                original_side = sorted(original_side, key=lambda note: note.time)
                self.assertEqual(len(original_side), len(converted_side))
                for before, after in zip(original_side, converted_side):
                    self.assertEqual((before.typ, before.time, before.hold), (after.typ, after.time, after.hold))
                    self.assertAlmostEqual(before.x, after.x)
                    self.assertAlmostEqual(after.floor, converted.floor(after.time), places=9)
                    self.assertAlmostEqual(before.speed if before.typ != 3 else 1.0, after.speed)
                    self.assertTrue(all(math.isfinite(coord) for coord in converted.pos_of(after)))

    def test_ds_speed_integration_including_9999_segment(self):
        line = self.chart.judge_lines[2]
        self.assertEqual(sum('zero-duration speed event' in notice for notice in self.notices), 4)
        self.assertAlmostEqual(line.floor(11656) - line.floor(11652), 9999 * 4 * 1.875 / 202)
        self.assertAlmostEqual(line.floor(11760) - line.floor(11648), 373.7060643564356)

    def test_exoplanetary_mirage_chart(self):
        path, = ROOT.glob('RPESupResearch/Exoplanetary Mirage*/*.json')
        source = json.loads(local_source(path))
        org, notices = convert(source)
        chart = Chart.from_dict(org)
        self.assertEqual(len(chart.judge_lines), 47)
        self.assertEqual(chart.notes_count, 3440)
        self.assertEqual(Counter(note.typ for line in chart.judge_lines for note in line.notes),
                         {1: 1152, 2: 538, 3: 211, 4: 1539})
        self.assertEqual(sum('zero-duration speed event' in notice for notice in notices), 2)

    def test_ds_alpha_jump_uses_new_value_at_boundary(self):
        checked = 0
        for source, line in zip(self.ds['judgeLineList'], self.chart.judge_lines):
            events = source['eventLayers'][0]['alphaEvents']
            for previous, current in zip(events, events[1:]):
                if previous['endTime'] != current['startTime'] or previous['end'] == current['start']:
                    continue
                whole, numerator, denominator = current['startTime']
                tick = whole * 32 + numerator * 32 / denominator
                self.assertAlmostEqual(line.opacity(tick), current['start'] / 255)
                self.assertAlmostEqual(line.opacity(math.nextafter(tick, -math.inf)), previous['end'] / 255)
                checked += 1
        self.assertGreater(checked, 0)

    def test_other_version_is_rejected_before_chart_parsing(self):
        with self.assertRaises(UnsupportedVersion):
            parse_rpe(dict(self.ds, META=dict(self.ds['META'], RPEVersion=159)))