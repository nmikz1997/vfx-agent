"""Closed-form ballistic particles. No history required for seeks."""

import cv2 as cv
import numpy as np


def emitter(seed):
    rng = np.random.default_rng(seed)
    phase, speed, angle, life = rng.uniform(size=(4, 120))
    life = 0.55 + life * 0.65
    vx = (angle - 0.5) * 2.1
    vy = -1.8 - speed * 1.55

    def draw(img, center, r, t, left, color):
        tint = np.array(
            {"amber": [65, 175, 255], "blue": [255, 190, 70], "purple": [255, 85, 200]}[
                color
            ]
        )
        age = (t - phase * life) % life
        x = vx * age
        y = vy * age + 2.5 * age**2
        brightness = (1 - age / life) * min(1.0, max(0.0, left * 5))
        h, w = img.shape[:2]
        cx, cy = center
        x0, y0 = max(0, cx - int(2 * r) - 4), max(0, cy - int(2 * r) - 4)
        region = img[y0 : min(h, cy + int(2 * r) + 4), x0 : min(w, cx + int(2 * r) + 4)]
        light = np.zeros_like(region)
        for i in np.flatnonzero(age <= t):
            p = round(cx - x0 + x[i] * r), round(cy - y0 + y[i] * r)
            q = (
                round(p[0] - vx[i] * r * 0.022),
                round(p[1] - (vy[i] + 5 * age[i]) * r * 0.022),
            )
            cv.line(
                light,
                p,
                q,
                tuple(tint * brightness[i]),
                max(1, round(r * 0.015)),
                cv.LINE_AA,
            )
        halo = cv.GaussianBlur(light, (0, 0), max(1.0, min(8.0, r * 0.04)))
        cv.add(region, cv.addWeighted(light, 1, halo, 1.8, 0), dst=region)

    return draw
