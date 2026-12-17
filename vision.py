"""CPU feature tracking for a static background and review overlays."""

import cv2 as cv
import numpy as np

import engine as e


def camera(name, start, x, y):
    points = []
    prior = None
    with e.frames(name, 360, 15) as (w, h, frames):
        point = np.float32([x * w, y * h, 1])
        for i, frame in enumerate(frames):
            if i / 15 < start:
                continue
            gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
            if prior is not None:
                transform = motion(prior, gray)
                if transform is None:
                    break
                point[:2] = transform @ point
            if not (0 <= point[0] < w and 0 <= point[1] < h):
                break
            points.append([i / 15, float(point[0] / w), float(point[1] / h)])
            prior = gray
    if len(points) < 2:
        raise ValueError("Insufficient background features")
    return points


def motion(before, after):
    p = cv.goodFeaturesToTrack(before, 300, 0.015, 8)
    if p is None or len(p) < 10:
        return None
    q, status, _ = cv.calcOpticalFlowPyrLK(before, after, p, None)
    ok = status.ravel() == 1
    if ok.sum() < 10:
        return None
    transform, inliers = cv.estimateAffinePartial2D(
        p[ok], q[ok], method=cv.RANSAC, ransacReprojThreshold=2
    )
    if transform is None or inliers.mean() < 0.55:
        return None
    return transform


def overlay(image, pts, seconds, ratio):
    h, w = image.shape[:2]
    scale = min(w / ratio, h)
    offset = ((w - scale * ratio) / 2, (h - scale) / 2)
    for x, y, t in [(x, y, t) for t, x, y in pts if abs(t - seconds) < 0.35]:
        p = (round(offset[0] + x * scale * ratio), round(offset[1] + y * scale))
        cv.circle(image, p, 4 if abs(t - seconds) < 0.05 else 2, (20, 240, 255), -1)
