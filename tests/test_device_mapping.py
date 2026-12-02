"""坐标映射 / 屏幕边界回归测试

覆盖：
1. 16:9 letterbox 水平居中偏移
2. 镜像不再产生 x == device_width 的越界坐标(off-by-one)
3. 镜像后 x == 0 对应 device_width - 1
4. 算法输出的越界坐标被截断回屏幕内
5. VNF 重规划后的坐标再次截断
6. 事件的时间戳 / 指针 / 动作在映射后保持
"""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from algo.algo_base import TouchAction, TouchEvent
from algo.touch_mapping import clamp_events_to_device, map_events_to_device


def events(*points, action=TouchAction.DOWN, pointer=0):
    return [TouchEvent((x, y), action, pointer) for x, y in points]


class LetterboxTest(unittest.TestCase):
    def test_16_9_centered_on_1080p(self):
        ans = {0: events((0.0, 0.0))}
        mapped, info = map_events_to_device(ans, (2400, 1080))
        self.assertEqual(info['field'], (1920, 1080))
        self.assertEqual(info['xoffset'], 240)
        self.assertEqual(info['scale_factor'], 1.5)
        self.assertEqual(mapped[0][0].pos, (240, 0))

    def test_16_9_centered_on_2340(self):
        ans = {0: events((0.0, 0.0))}
        _, info = map_events_to_device(ans, (2340, 1080))
        self.assertEqual(info['xoffset'], 210)

    def test_51_4s_taps_stay_on_one_line(self):
        # DesultorySignals AT 51.386s 的三个 TAP 的 Algo3 目标坐标
        logical = [(879.4, 576.0), (1103.8, 576.0), (615.2, 576.0)]
        ans = {5536: events(*logical[:2]), 5544: events(logical[2])}
        mapped, info = map_events_to_device(ans, (2400, 1080))
        xs = [ev.pos[0] for batch in mapped.values() for ev in batch]
        ys = {ev.pos[1] for batch in mapped.values() for ev in batch}
        self.assertEqual(info['clamped'], 0)
        self.assertEqual(ys, {864})
        self.assertEqual(xs, [1559, 1896, 1163])
        self.assertEqual(len(set(xs)), 3)


class MirrorTest(unittest.TestCase):
    def test_mirror_never_exceeds_device_width(self):
        ans = {0: events((0.0, 360.0), (1280.0, 360.0), (640.0, 360.0))}
        mapped, info = map_events_to_device(ans, (2400, 1080), mirror=True)
        xs = [ev.pos[0] for ev in mapped[0]]
        self.assertEqual(info['clamped'], 0)
        self.assertTrue(all(0 <= x <= 2399 for x in xs), xs)
        self.assertNotIn(2400, xs)

    def test_mirror_of_logical_zero_stays_inside_screen(self):
        # 逻辑 0 落在 letterbox 左边框(240)，镜像后应为 2399-240=2159。
        # 旧实现用 device_width - x 会得到 2160，越界一像素。
        ans = {0: events((0.0, 0.0))}
        mapped, info = map_events_to_device(ans, (2400, 1080), mirror=True)
        self.assertEqual(mapped[0][0].pos[0], 2399 - info['xoffset'])
        self.assertNotEqual(mapped[0][0].pos[0], 2400 - info['xoffset'])

    def test_mirror_is_symmetric_around_screen_center(self):
        ans = {0: events((240.0, 0.0))}
        mapped, info = map_events_to_device(ans, (2400, 1080))
        plain = mapped[0][0].pos[0]
        ans = {0: events((240.0, 0.0))}
        mapped, info = map_events_to_device(ans, (2400, 1080), mirror=True)
        self.assertEqual(plain + mapped[0][0].pos[0], 2399)


class ClampTest(unittest.TestCase):
    def test_negative_coordinates_are_clamped(self):
        ans = {0: events((-600.0, -50.0))}
        mapped, info = map_events_to_device(ans, (2400, 1080))
        self.assertEqual(mapped[0][0].pos, (0, 0))
        self.assertEqual(info['clamped'], 1)

    def test_bottom_overflow_is_clamped(self):
        ans = {0: events((640.0, 800.0))}
        mapped, info = map_events_to_device(ans, (2400, 1080))
        self.assertEqual(mapped[0][0].pos[1], 1079)
        self.assertEqual(info['clamped'], 1)

    def test_clamp_events_to_device_after_replan(self):
        ans = {0: events((2600.0, 1200.0), (100.0, 500.0), (-5.0, 500.0))}
        clamped = clamp_events_to_device(ans, (2400, 1080))
        self.assertEqual(clamped, 2)
        self.assertEqual(ans[0][0].pos, (2399, 1079))
        self.assertEqual(ans[0][1].pos, (100.0, 500.0))
        self.assertEqual(ans[0][2].pos, (0, 500.0))

    def test_clamp_events_to_device_leaves_in_range_untouched(self):
        ans = {0: events((100.0, 500.0))}
        before = ans[0][0]
        self.assertEqual(clamp_events_to_device(ans, (2400, 1080)), 0)
        self.assertIs(ans[0][0], before)


class PreservationTest(unittest.TestCase):
    def test_timestamps_actions_pointers_survive(self):
        ans = {
            100: [TouchEvent((10.0, 20.0), TouchAction.DOWN, 3)],
            108: [TouchEvent((11.0, 21.0), TouchAction.MOVE, 3)],
            130: [TouchEvent((12.0, 22.0), TouchAction.UP, 3)],
        }
        mapped, _ = map_events_to_device(ans, (2400, 1080))
        self.assertEqual(sorted(mapped), [100, 108, 130])
        self.assertEqual([mapped[k][0].action for k in (100, 108, 130)],
                         [TouchAction.DOWN, TouchAction.MOVE, TouchAction.UP])
        self.assertTrue(all(mapped[k][0].pointer == 3 for k in mapped))


if __name__ == '__main__':
    unittest.main()
