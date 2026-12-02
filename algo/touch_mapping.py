'''Algo 输出坐标 -> 设备物理像素 的映射与边界约束。

单独成模块以便脱离 GUI/ADB 依赖做单元测试。
'''
from __future__ import annotations


def _clamp_point(x, y, device_size):
    max_x = device_size[0] - 1
    max_y = device_size[1] - 1
    return min(max(x, 0), max_x), min(max(y, 0), max_y)


def map_events_to_device(ans, device_size, mirror=False):
    '''把算法输出的 1280x720 逻辑坐标映射为设备物理像素。

    x 按设备高度等比缩放后水平居中(16:9 letterbox)，y 按高度缩放。
    越界坐标会截断到屏幕内：scrcpy 收到屏幕外坐标时由设备端落到边缘，
    表现为"点到了别的地方"。
    返回 (新事件表, 映射信息)。
    '''
    dev_w, dev_h = device_size
    height = dev_h
    width = height * 16 // 9
    xoffset = (dev_w - width) // 2
    scale_factor = height / 720

    clamped = 0
    mapped = {}
    for ms, evs in ans.items():
        out = []
        for ev in evs:
            x, y = ev.pos
            x = xoffset + round(x * scale_factor)
            if mirror:
                x = dev_w - 1 - x
            y = round(y * scale_factor)
            cx, cy = _clamp_point(x, y, device_size)
            if (cx, cy) != (x, y):
                clamped += 1
            out.append(ev._replace(pos=(cx, cy)))
        mapped[ms] = out

    info = {
        'device': (dev_w, dev_h),
        'field': (width, height),
        'xoffset': xoffset,
        'scale_factor': scale_factor,
        'mirror': mirror,
        'clamped': clamped,
    }
    return mapped, info


def clamp_events_to_device(ans, device_size):
    '''把(重规划后的)坐标再限制回屏幕内，返回被截断的点数。'''
    clamped = 0
    for ms, evs in ans.items():
        out = []
        for ev in evs:
            x, y = ev.pos
            cx, cy = _clamp_point(x, y, device_size)
            if (cx, cy) != (x, y):
                clamped += 1
                out.append(ev._replace(pos=(cx, cy)))
            else:
                out.append(ev)
        ans[ms] = out
    return clamped
