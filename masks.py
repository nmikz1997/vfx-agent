"""Foreground holdouts. High relative inverse depth means near, never metres."""

import hashlib
from pathlib import Path
from typing import Literal

import cv2 as cv
import numpy as np
from pydantic import Field

import model_registry
from schema import Model

ROOT = Path(__file__).resolve().parent


class Holdout(Model):
    mode: Literal["person", "depth", "box"]
    threshold: float = Field(default=0.55, ge=0, le=1)
    box: list[float] = Field(default_factory=list, max_length=4)
    invert: bool = False
    model_sha256: str = Field(default="", pattern="^([a-f0-9]{64})?$")


def model_path(spec):
    if spec.mode == "box":
        return None
    if spec.mode == "person":
        import mediapipe as mp

        path = (
            Path(mp.__file__).parent
            / "modules/selfie_segmentation/selfie_segmentation.tflite"
        )
    else:
        path = ROOT / "models/depth-small.onnx"
    if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
        raise ValueError("DEPENDENCY_MISSING")
    with path.open("rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
    if spec.model_sha256 and actual != spec.model_sha256:
        raise ValueError("ASSET_CHANGED: model")
    if spec.mode == "depth" and not spec.model_sha256:
        raise ValueError("Supply approved depth model SHA256")
    spec.model_sha256 = actual
    return path


def rectangle(box, w, h):
    if len(box) != 4 or not all(0 <= v <= 1 for v in box):
        raise ValueError("Expected normalized left, top, width, height")
    x, y, a, b = [round(v * s) for v, s in zip(box, [w, h, w, h], strict=True)]
    if min(a, b) < 3 or x + a > w or y + b > h or a * b >= w * h:
        raise ValueError("Box must include foreground and leave some background")
    return x, y, a, b


def object_mask(img, box):
    h, w = img.shape[:2]
    mask = np.zeros((h, w), np.uint8)
    cv.grabCut(img, mask, rectangle(box, w, h), None, None, 2, cv.GC_INIT_WITH_RECT)
    return (mask % 2).astype(np.float32)


def depth(net, img):
    rgb = cv.resize(img, (518, 518))[:, :, ::-1].astype(np.float32) / 255
    tensor = (rgb - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    net.setInput(tensor.transpose(2, 0, 1)[None].astype(np.float32))
    a = net.forward().squeeze()
    if a.ndim != 2 or not np.isfinite(a).all():
        raise ValueError("Invalid depth output")
    lo, hi = np.percentile(a, [2, 98])
    return np.clip((a - lo) / max(hi - lo, 1e-6), 0, 1).astype(np.float32)


class Matte:
    def __init__(self, spec):
        self.spec = spec
        self.last = None
        self.prev = None
        model_path(spec)
        if spec.mode == "person":
            from mediapipe.python.solutions.selfie_segmentation import (
                SelfieSegmentation,
            )

            self.net = SelfieSegmentation(model_selection=0)
        elif spec.mode == "depth":
            with model_registry.locked("depth"):
                self.net = cv.dnn.readNetFromONNX(str(model_path(spec)))

    def __call__(self, frame):
        h, w = frame.shape[:2]
        scale = min(1.0, 480 / max(h, w))
        img = cv.resize(frame, None, fx=scale, fy=scale)
        if self.spec.mode == "box":
            raw = object_mask(img, self.spec.box)
        elif self.spec.mode == "person":
            raw = self.net.process(cv.cvtColor(img, cv.COLOR_BGR2RGB)).segmentation_mask
        else:
            raw = depth(self.net, img)
        tiny = cv.resize(img, (32, 32))
        if self.last is not None and cv.absdiff(tiny, self.prev).mean() < 32:
            raw = 0.75 * raw + 0.25 * self.last
        self.last, self.prev = raw, tiny
        alpha = np.clip((raw - self.spec.threshold) * 8 + 0.5, 0, 1)
        if self.spec.invert:
            alpha = 1 - alpha
        return cv.resize(cv.GaussianBlur(alpha, (5, 5), 1), (w, h))[..., None]


def restore(img, original, alpha):
    img[:] = np.rint(original * alpha + img * (1 - alpha)).astype(np.uint8)
