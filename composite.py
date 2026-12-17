"""Render local RGBA tiles with time-based seeded motion."""

import os
from math import cos, sin, tau

import cv2 as cv
import numpy as np


def color_vec(hex_color):
    return np.array(list(bytes.fromhex(hex_color[1:]))[::-1], dtype=np.float32)


def tile(layer, seed, t):
    p = layer.params
    a = np.zeros((256, 256), np.float32)
    rgb = color_vec(p.color)
    rng = np.random.default_rng(seed)
    if layer.type == "lightning":
        rng = np.random.default_rng(seed + int(t * p.frequency))
        path = np.column_stack(
            (128 + np.cumsum(rng.normal(0, 7, 29)), np.linspace(12, 244, 29))
        ).astype(np.int32)
        path[:, 0] = np.clip(path[:, 0], 55, 201)
        cv.polylines(a, [path], False, 1, max(1, round(p.thickness * 100)))
        for _ in range(p.branches):
            pt = path[rng.integers(2, 23)]
            branch = np.cumsum(
                rng.normal([rng.choice([-7, 7]), 5], [5, 5], (8, 2)), axis=0
            )
            cv.polylines(
                a, [np.vstack([pt, pt + branch]).astype(np.int32)], False, 0.82, 1
            )
        a += 0.8 * cv.GaussianBlur(a, (0, 0), 4) + 0.9 * cv.GaussianBlur(a, (0, 0), 10)
    elif layer.type == "sparks":
        for angle, phase, speed in rng.uniform(0, 1, (p.count, 3)):
            age = (t + phase) % 1

            def point(u, speed=speed, angle=angle):
                d = p.velocity * u * (30 + 70 * speed)
                return round(128 + d * cos(angle * tau)), round(
                    128 + d * sin(angle * tau) + 20 * p.gravity * u * u
                )

            cv.line(a, point(age), point(max(0, age - 0.048)), 1 - age, 2)
        a += cv.GaussianBlur(a, (0, 0), 1.5)
    elif layer.type == "glow":
        y, x = np.ogrid[-128:128, -128:128]
        a = np.exp(-(x * x + y * y) / 3900).astype(np.float32) * p.intensity
    else:
        smoke = layer.type == "smoke"
        for phase, drift, speed in rng.uniform(0, 1, (95, 3)):
            u = (phase + t * (0.38 if smoke else 1.35) * (0.68 + 0.48 * speed)) % 1
            dx = (drift - 0.5) * (32 + 42 * u if smoke else 79 * (1 - u))
            if smoke:
                dx += p.wind[0] * 65 * u + 11 * sin(6 * u + 3 * phase)
                y = 162 + 130 * u * p.wind[1]
            else:
                dx += 24 * sin(8 * u + 5 * phase) * p.turbulence * u
                y = 170 - u * (105 + 45 * speed)
            r = int(10 + 24 * u if smoke else 4 + 18 * (1 - u))
            cv.circle(a, (round(128 + dx), round(y)), r, float((1 - u) ** 0.8), -1)
        a = cv.GaussianBlur(a, (0, 0), 7 if smoke else 3) * (
            p.density if smoke else 1.25 * p.intensity
        )
    if layer.type == "fire":
        rgb = rgb + (255 - rgb) * np.clip((a[..., None] - 0.5) * 0.58, 0, 0.45)
    elif layer.type in ("lightning", "sparks"):
        rgb = rgb + (255 - rgb) * np.clip((a[..., None] - 0.54) * 1.75, 0, 1)
    return np.dstack([np.broadcast_to(rgb, (256, 256, 3)), np.minimum(a, 1)])


def compose(preset):
    def draw(frame, center, radius, time, remaining, color):
        h, w = frame.shape[:2]
        for i, c in enumerate(preset.components):
            t = time - c.delay
            if t < 0:
                continue
            opacity = c.opacity
            if c.animation:
                times, values = zip(*c.animation, strict=True)
                opacity *= np.interp(t / (t + remaining), times, values)
            if not opacity:
                continue
            x = round(center[0] + c.offset_x * w)
            y = round(center[1] + c.offset_y * h)
            r = max(1, round(radius * c.scale))
            x0, y0 = max(0, x - r), max(0, y - r)
            x1, y1 = min(w, x + r), min(h, y + r)
            if x1 <= x0 or y1 <= y0:
                continue
            layer = tile(c, preset.seed + i, t)
            # Sample only visible pixels, even when a layer extends offscreen.
            matrix = np.float32(
                [
                    [128 / r, 0, 128 * (x0 - x + r) / r],
                    [0, 128 / r, 128 * (y0 - y + r) / r],
                ]
            )
            img = cv.warpAffine(
                layer,
                matrix,
                (x1 - x0, y1 - y0),
                flags=cv.WARP_INVERSE_MAP | cv.INTER_LINEAR,
            )
            dst = frame[y0:y1, x0:x1]
            if os.getenv("VFX_BLEND") == "egl":
                from gpu_blend import blend

                blend(dst, img, opacity, c.blend_mode)
                continue
            alpha = img[:, :, 3:] * opacity
            rgb = img[:, :, :3]
            if c.blend_mode == "normal":
                rgb = rgb - dst
            elif c.blend_mode == "screen":
                rgb = rgb * (1 - dst.astype(np.float32) / 255)
            dst[:] = np.clip(dst + rgb * alpha, 0, 255)

    return draw
