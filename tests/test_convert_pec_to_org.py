import json
import math
import unittest
from collections import Counter
from pathlib import Path

from chart import Chart
from convert_ds_at_to_rpe import local_source
from convert_pec_to_org import ConversionError, convert, easing


class PecToOrgTests(unittest.TestCase):
    def test_events_notes_and_tempo(self):
        chart, notices = convert('''175
bp 0 120
bp 2 240
cp 0 0 1024 700
cd 0 0 30
ca 0 0 255
cv 0 0 5.85
cm 0 1 3 2048 1400 1
n1 0 1 1024 1 0 # 2 & 1
n2 0 1 3 0 2 0
n3 0 2 0 1 0
n4 0 3 0 1 1
''')
        parsed = Chart.from_dict(json.loads(json.dumps(chart)))
        line = parsed.judge_lines[0]
        self.assertAlmostEqual(parsed.offset, .025)
        self.assertEqual(parsed.notes_count, 3)
        self.assertEqual(Counter(note.typ for note in line.notes), {1: 1, 3: 1, 4: 1})
        self.assertAlmostEqual(line.notes_above[0].x, 1 / .1125)
        self.assertEqual(line.notes_above[0].speed, 2)
        self.assertEqual(line.notes_below[0].hold, 48)
        self.assertAlmostEqual(line.floor(32), .83175 * .5)
        self.assertAlmostEqual(line.angle(0), -30)
        self.assertAlmostEqual(line.pos(64)[0], (0.5 + 1 / 3) * 1280)
        self.assertTrue(any('fake note omitted' in notice for notice in notices))

    def test_jump_and_unsupported_features(self):
        chart, notices = convert('''0
bp 0 120
cp 0 0 0 0
cp 0 1 2048 1400
n1 0 2 0 1 0
& 2
''')
        line = Chart.from_dict(chart).judge_lines[0]
        self.assertAlmostEqual(line.pos(math.nextafter(32, -math.inf))[0], 0)
        self.assertAlmostEqual(line.pos(32)[0], 1280)
        self.assertTrue(any('note size' in notice for notice in notices))
        with self.assertRaises(ConversionError):
            convert('0\nbp 0 120\nca 0 0 -1\n')
        with self.assertRaises(ConversionError):
            convert('0\nbp 0 120\nunknown 0 0\n')

    def test_easing_endpoints(self):
        for kind in range(32):
            with self.subTest(kind=kind):
                self.assertAlmostEqual(easing(kind, 0), 0, places=6)
                self.assertAlmostEqual(easing(kind, 1), 1, places=6)
        with self.assertRaises(ConversionError):
            easing(32, .5)

    def test_sample(self):
        source = Path(__file__).resolve().parents[1] / 'PECSupportResearch/43290741.json'
        chart, notices = convert(local_source(source).decode('utf-8-sig'))
        parsed = Chart.from_dict(json.loads(json.dumps(chart, allow_nan=False)))
        self.assertEqual(parsed.notes_count, 740)
        self.assertEqual(Counter(note.typ for line in parsed.judge_lines for note in line.notes),
                         {1: 297, 2: 195, 3: 191, 4: 57})
        self.assertTrue(all(math.isfinite(value) for line in parsed.judge_lines
                            for note in line.notes for value in line.pos_of(note)))
        self.assertEqual(len(notices), 3)


if __name__ == '__main__':
    unittest.main()