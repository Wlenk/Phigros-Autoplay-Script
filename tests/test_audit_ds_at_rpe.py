import unittest

from audit_ds_at_rpe import audit


def fixture():
    source_note = dict(type=3, time=64, holdTime=64, speed=2, floorPosition=2, positionX=0)
    source_events = [dict(startTime=start, endTime=end, value=speed, floorPosition=floor)
                     for start, end, speed, floor in ((32, 64, 2, 0), (64, 64, 999, 2),
                                                      (64, 96, 2, 2), (96, 128, 4, 4))]
    target_events = [dict(startTime=[event['startTime'] // 32, 0, 1],
                          endTime=[event['endTime'] // 32, 0, 1],
                          start=4.5 * event['value'], end=4.5 * event['value']) for event in source_events]
    target_note = dict(type=2, above=1, startTime=[2, 0, 1], endTime=[4, 0, 1], speed=1, positionX=0)
    return (dict(judgeLineList=[dict(bpm=60, notesAbove=[source_note], notesBelow=[], speedEvents=source_events)]),
            dict(BPMList=[dict(bpm=60, startTime=[0, 0, 1])],
                 judgeLineList=[dict(notes=[target_note], eventLayers=[dict(speedEvents=target_events)])]))


class NumericalAuditTests(unittest.TestCase):
    def test_missing_event_floors_are_reconstructed(self):
        source, target = fixture()
        for event in source['judgeLineList'][0]['speedEvents']:
            del event['floorPosition']
        report = audit(source, target)
        self.assertEqual(report['lines'][0]['pgr']['reconstructed_floors'], 4)
        self.assertEqual(report['metrics']['head_at_hit']['max_error']['delta'], 0.0)
        self.assertEqual(report['notes'][0]['metrics']['hold_initial_length']['max_error']['delta'], 0.0)

    def test_first_event_zero_length_and_hold_crossing_speed_boundary(self):
        report = audit(*fixture())
        line = report['lines'][0]
        self.assertEqual(line['pgr']['first_start_s'], 1.0)
        self.assertEqual(line['rpe']['zero_length'], [(1, 2.0, 4495.5)])
        self.assertEqual(report['missing_pgr_note_intervals'], 1)
        self.assertEqual(len(report['hold_beyond']['latest_note_start']), 1)
        self.assertEqual(report['hold_beyond']['last_pgr_event_end'], [])
        metrics = report['metrics']
        self.assertIsNone(metrics['line_speed']['first'])
        self.assertIsNone(metrics['approach_height']['first'])
        self.assertEqual(metrics['hold_initial_length']['max_error']['pgr'], 6.0)
        self.assertIsNone(metrics['hold_initial_length']['first'])
        self.assertIsNone(metrics['hold_tail_speed']['first'])
        self.assertEqual(report['notes'][0]['hold_at_pgr_end']['delta'], 0.0)

    def test_overlapping_reordered_events_flagged_without_comparison(self):
        source, target = fixture()
        events = target['judgeLineList'][0]['eventLayers'][0]['speedEvents']
        events[2], events[3] = events[3], events[2]
        report = audit(source, target)
        self.assertEqual(report['lines'][0]['rpe']['unordered'], [3])
        self.assertEqual(report['skipped_lines'], [0])
        self.assertEqual(report['notes'], [])

    def test_hold_end_beyond_event_support(self):
        source, target = fixture()
        source['judgeLineList'][0]['notesAbove'][0]['holdTime'] = 96
        target['judgeLineList'][0]['notes'][0]['endTime'] = [5, 0, 1]
        report = audit(source, target)
        self.assertEqual(report['hold_beyond']['last_pgr_event_end'][0]['bound_s'], 4.0)
        self.assertNotIn('hold_tail_speed', report['metrics'])
        self.assertEqual(report['notes'][0]['hold_model']['status'], 'missing PGR speed coverage')

    def test_hold_remaining_length_finds_interior_extremum(self):
        source, target = fixture()
        events = target['judgeLineList'][0]['eventLayers'][0]['speedEvents']
        events[-1].update(start=9, end=27)
        report = audit(source, target)
        peak = report['metrics']['hold_remaining_length']['max_error']
        self.assertEqual(peak['time_s'], 3.5)
        self.assertEqual(peak['delta'], 0.5)

    def test_hold_uses_high_speed_event_and_ignores_json_note_speed(self):
        source, target = fixture()
        source_line = source['judgeLineList'][0]
        source_line['notesAbove'][0]['speed'] = 123
        source_line['speedEvents'][-1]['value'] = 9999
        target['judgeLineList'][0]['eventLayers'][0]['speedEvents'][-1].update(start=44995.5, end=44995.5)
        current = audit(source, target)['metrics']['hold_initial_length']['max_error']
        legacy = audit(source, target, legacy_hold_model=True)['metrics']['hold_initial_length']['max_error']
        self.assertEqual((current['pgr'], current['rpe'], current['delta']), (10001, 10001, 0))
        self.assertEqual(legacy['pgr'], 246)


if __name__ == '__main__':
    unittest.main()