"""Plugins modify one BGR frame. Time and remaining are in seconds."""

from math import cos, exp, pi, sin, tau

import cv2 as cv
import numpy as np


def orange(frame, center, radius, time, remaining, color):
    r = radius * min(1, remaining * 7) * (1 - exp(-13 * time) * cos(21 * time))
    if r < 2:
        return
    x, y = center
    y -= int(r * 0.06 * sin(time * 6))

    def p(a, b):
        return int(x + a * r), int(y + b * r)

    def oval(a, b, u, v, c, angle=0):
        cv.ellipse(
            frame, p(a, b), (int(u * r), int(v * r)), angle, 0, 360, c, -1, cv.LINE_AA
        )

    dark = (18, 36, 84)
    oval(0.32, -1, 0.42, 0.17, (36, 96, 20), -28)
    oval(0.32, -1, 0.39, 0.135, (45, 196, 98), -28)
    cv.line(
        frame, p(0, -0.72), p(-0.11, -1.17), dark, max(1, int(r * 0.08)), cv.LINE_AA
    )
    oval(0, 0, 1, 0.94, dark)
    for j in range(50):
        k = j / 50
        oval(
            -0.26 * k,
            -0.31 * k,
            0.96 * (1 - k),
            0.90 * (1 - k),
            (int(6 + 62 * k), int(87 + 128 * k), 255),
        )
    oval(-0.48, -0.54, 0.19, 0.055, (173, 250, 255), -32)
    for d in [-1, 1]:
        oval(0.52 * d, 0.19, 0.15, 0.072, (54, 95, 255))
        if d == 1 and 0.64 < time % 2 < 0.83:
            cv.ellipse(
                frame,
                p(0.37, 0.04),
                (int(0.12 * r), int(0.08 * r)),
                0,
                180,
                360,
                dark,
                max(1, int(0.05 * r)),
                cv.LINE_AA,
            )
        else:
            oval(0.37 * d, 0, 0.115, 0.15, dark)
            oval(0.37 * d - 0.035, -0.05, 0.045, 0.05, (255, 255, 255))
    cv.ellipse(
        frame,
        p(0, 0.12),
        (int(0.16 * r), int(0.17 * r)),
        0,
        0,
        180,
        dark,
        -1,
        cv.LINE_AA,
    )
    oval(0, 0.235, 0.09, 0.038, (115, 120, 255))


def magic(frame, center, radius, time, remaining, color):
    r = radius * min(1, time * 3, remaining * 5)
    if r < 3:
        return
    x, y = center
    extent = int(r * 2) + 8
    left, t = max(0, x - extent), max(0, y - extent)
    roi = frame[t : y + extent, left : x + extent]
    if not roi.size:
        return
    mask = np.zeros(roi.shape[:2], np.uint8)

    def p(a, d):
        return round(x - left + r * d * cos(a)), round(y - t + r * d * sin(a))

    thick = max(1, round(r / 90))

    def line(a, b, v=240, w=1):
        cv.line(mask, a, b, v, w, cv.LINE_AA)

    for d in [0.32, 0.57, 0.62, 0.79, 0.96, 1]:
        cv.circle(
            mask, p(0, 0), int(r * d), 215, thick if d in (0.62, 1) else 1, cv.LINE_AA
        )
    for j in range(7):
        a = j * tau / 7 + time * 0.75
        line(p(a, 0.58), p(a + 2 * tau / 7, 0.58), 220, thick)
        line(p(a, 0.32), p(a + 0.42, 0.56))
        cv.circle(mask, p(a, 0.58), thick + 1, 255, -1)
    for j in range(42):
        a = j * tau / 42 - time * 0.56
        line(p(a, 0.82), p(a + 0.04, 0.93), 210, thick)
        line(p(a + 0.04, 0.93), p(a + 0.084, 0.83 if j % 2 else 0.91))
        line(p(a, 1), p(a, 1.09 if j % 3 == 0 else 1.035))
        if j % 3 == 0:
            cv.ellipse(
                mask,
                p(0, 0),
                (int(r * 0.72),) * 2,
                a * 180 / pi,
                0,
                17,
                222,
                thick,
                cv.LINE_AA,
            )
    for j in range(160):
        u = (time * 1.7 + j * 0.618) % 1
        a = j * 2.399 + time * 0.6 + u * 0.34
        d = 1 + u * (0.18 + 0.58 * sin(j) ** 2)
        line(p(a, d), p(a + 0.025, d + 0.04), int(255 * (1 - u)), 1 + j % 2)
    halo = cv.GaussianBlur(mask, (0, 0), max(1, r * 0.027))
    lit = cv.addWeighted(mask, 1, halo, 2, 0)
    warm = cv.addWeighted(lit, 1, cv.GaussianBlur(halo, (0, 0), max(1, r * 0.06)), 2, 0)
    channels = [mask // 2, cv.addWeighted(lit, 0.84, halo, 0.3, 0), warm]
    if color == "blue":
        channels.reverse()
    if color == "purple":
        channels = [warm, mask // 2, lit]
    cv.add(roi, cv.merge(channels), dst=roi)


EFFECTS = {"orange": orange, "magic_circle": magic}
