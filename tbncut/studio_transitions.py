"""Four transitions for the simple editor, redrawn in numpy from GL Transitions (https://github.com/gl-transitions/gl-transitions).

WhipPan by gre, CrossZoom by rectalogic, FilmBurn by Anastasia Dunbar and GlitchDisplace by Matt DesLauriers.
MIT License, Copyright (c) 2017-present gl-transitions contributors: the full notice is in LICENSES/gl-transitions.txt.

A transition lies over the last frames of one shot and the first frames of the next, and holds the other shot's nearest
frame still behind it. Nothing gets longer or shorter, so the cut stays on its beat. Pictures are float RGB, 0 to 1."""
import json
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np

NAMES = {"whip": "Whip pan", "zoom": "Zoom", "leak": "Light leak", "glitch": "Glitch"}
SIDE_FRAMES = {"whip": 5, "zoom": 6, "leak": 7, "glitch": 4}  # frames on each side of the cut
LEAST_SIDE = 2


def side_frames(name: str, before: int, after: int) -> int:
    """Never more than a third of either shot, so a short flash is still seen."""
    return max(LEAST_SIDE, min(SIDE_FRAMES[name], before // 3, after // 3))


def _box(img: np.ndarray, length: float) -> np.ndarray:
    k = int(round(length))
    return img if k < 2 else cv2.blur(img, (k, 1), borderType=cv2.BORDER_REPLICATE)


def whip(a: np.ndarray, b: np.ndarray, p: float) -> np.ndarray:
    w = a.shape[1]
    h = 1 - abs(2 * p - 1)
    e = 0.5 * h * (0.1 + 0.9 * h * h)
    x = int(round((e if p < 0.5 else 1 - e) * w))
    strip = _box(np.hstack([a, b]), 0.4 * h * (0.1 + 2.7 * h * h) / 2.8 * w)
    return strip[:, x:x + w]


def _toward(img: np.ndarray, centre: tuple[float, float], amount: float) -> np.ndarray:
    """Every pixel read from `amount` of the way to the centre."""
    h, w = img.shape[:2]
    m = np.float32([[1 - amount, 0, centre[0] * w * amount], [0, 1 - amount, centre[1] * h * amount]])
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)


def zoom(a: np.ndarray, b: np.ndarray, p: float, steps: int = 12) -> np.ndarray:
    t = p * 2
    fade = 0.5 * 2 ** (10 * (t - 1)) if t < 1 else 0.5 * (2 - 2 ** (-10 * (t - 1)))
    strength = 0.4 / 2 * (1 - math.cos(2 * math.pi * p))
    centre = (0.25 + 0.5 * p, 0.5)
    img = cv2.addWeighted(a, 1 - fade, b, fade, 0)
    # two passes, one filling the gaps of the other: 144 samples for the price of 24, so no visible steps
    fine = sum(_toward(img, centre, strength * k / steps ** 2) for k in range(steps)) / steps
    at = [(k + 0.5) / steps for k in range(steps)]
    weight = [q - q * q for q in at]
    return sum(_toward(fine, centre, strength * q) * w for q, w in zip(at, weight)) / sum(weight)


def _fract(x):
    return x - np.floor(x)


def _rand(x: float, seed: float = 2.31) -> float:
    return float(_fract(math.sin(x * 24.9898 + seed) * 43758.5453))


def _smooth(x: float) -> float:
    return 1 - 2 * (1 - x) ** 2 if x > 0.5 else 2 * x * x


def _noise(x: float, y: float, k: float, seed: float = 2.31) -> float:
    def corner(cx, cy, n):
        return float(_fract(math.sin((cx + 10) * (12.9898 + n * 0.5) + (cy + 10) * (78.233 + seed)) * 43758.5453))

    def at(cx, cy):
        lo, hi = corner(cx, cy, math.floor(k)), corner(cx, cy, math.floor(k + 1))
        return lo + (hi - lo) * _smooth(k - math.floor(k))
    fx, fy = math.floor(x), math.floor(y)
    ex, ey = _smooth(x - fx), _smooth(y - fy)
    top, low = at(fx, fy) + (at(fx + 1, fy) - at(fx, fy)) * ex, at(fx, fy + 1) + (at(fx + 1, fy + 1) - at(fx, fy + 1)) * ex
    return top + (low - top) * ey


def leak(a: np.ndarray, b: np.ndarray, p: float) -> np.ndarray:
    h, w = a.shape[:2]
    y, x = np.mgrid[0:240, 0:135].astype(np.float32)  # the glow is soft: drawn small, then enlarged
    x, y, glow = (x + 0.5) / 135, 1 - (y + 0.5) / 240, 0
    for i in range(13):
        glow = glow + np.sin(x * _rand(i) * 6 + p * 8 + _rand(i + 1.43)) * np.sin(y * _rand(i + 4.4) * 6 + p * 6 + _rand(i + 2.4))
        dx, sharp = x - _noise(p * 1.3, p * 1.3, i + 1), 20 + 50 * _rand(i)
        dy = y - _noise(p * 0.5, p * 0.5, i + 6.25)
        glow = glow + np.where(np.abs(dx) * sharp < 1, 1 - np.clip(np.hypot(dx, dy) * sharp, 0, 1), 0)
    rise = math.sin(p * math.pi)
    glow = np.clip((glow + 4) / 11, 0, None)
    light = np.dstack([glow, (glow * 0.7) ** (2 - rise), (glow * 0.6) ** 1.3]) * rise
    img = b if p > 0.5 else a
    img = cv2.GaussianBlur(img, (0, 0), max(0.1, rise * 0.03 * 0.6 * w))
    return np.clip(img + cv2.resize(light.astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC), 0, 1)


def _snap(t: float) -> float:
    return 0.5 * 2 ** (20 * t - 10) if t < 0.5 else 1 - 0.5 * 2 ** (10 - 20 * t)


def _step(lo: float, hi: float, x: float) -> float:
    t = min(1.0, max(0.0, (x - lo) / (hi - lo)))
    return t * t * (3 - 2 * t)


def glitch(a: np.ndarray, b: np.ndarray, p: float) -> np.ndarray:
    h, w = a.shape[:2]
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)

    def moved(img, by, depth, strength):  # the picture's own red and green push it around
        dx, dy = ((by[..., k] * (0.33 - depth) + 0.33 * depth) * strength for k in (0, 1))
        return cv2.remap(img, x + dx * w, y - dy * h, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    to, fro = moved(b, a, 0.7, 1 - _snap(p)), moved(a, b, 0.5, 1 - 2 ** (-10 * p))
    grey = np.minimum(to, fro) @ np.float32([0.299, 0.587, 0.114]) * 2
    m, n, v = _step(0, 0.5, p), 1 - _step(0.5, 1, p), _snap(p)
    first, second = a * (1 - m) + grey[..., None] * m, b * (1 - n) + to * n
    return np.clip(first * (1 - v) + second * v, 0, 1)


DRAW = {"whip": whip, "zoom": zoom, "leak": leak, "glitch": glitch}


def _tags(video: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=color_space,color_primaries,color_transfer,color_range", "-of", "json", str(video)],
                         capture_output=True, text=True, check=True).stdout
    return {k: v for k, v in json.loads(out)["streams"][0].items() if v not in ("unknown", "", "reserved")}


def frames(video: Path, w: int, h: int, pick: str = ""):
    """The video's frames as float RGB, one at a time."""
    vf = f"{pick + ',' if pick else ''}scale=in_color_matrix=bt709:in_range=tv,format=rgb24"
    cmd = ["ffmpeg", "-v", "error", "-i", str(video), "-vf", vf, "-fps_mode", "passthrough", "-f", "rawvideo", "-"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as run:
        while len(raw := run.stdout.read(w * h * 3)) == w * h * 3:
            yield np.frombuffer(raw, np.uint8).reshape(h, w, 3).astype(np.float32) / 255


def one_frame(video: Path, k: int, w: int, h: int) -> np.ndarray:
    return next(frames(video, w, h, f"select=eq(n\\,{k})"))


def treat(piece: Path, n: int, size: tuple[int, int], into: tuple | None, out_of: tuple | None, out: Path, crf: str, preset: str) -> None:
    """`piece` again with a transition over its start and/or its end. into: (name, last frame of the shot before,
    frames per side); out_of: (name, first frame of the shot after, frames per side)."""
    w, h = size
    names = {"color_space": "-colorspace", "color_primaries": "-color_primaries", "color_transfer": "-color_trc", "color_range": "-color_range"}
    tags = [x for k, v in _tags(piece).items() for x in (names[k], v)]
    tmp = out.with_name(out.stem + ".tmp.mp4")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", "30", "-i", "-",
           "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-preset", preset, "-crf", crf,
           "-bf", "0", *tags, "-video_track_timescale", "15360", str(tmp)]
    count = 0
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as run:
        for i, f in enumerate(frames(piece, w, h)):
            if into and i < into[2]:
                f = DRAW[into[0]](into[1], f, (into[2] + i + 0.5) / (2 * into[2]))
            if out_of and i >= n - out_of[2]:
                f = DRAW[out_of[0]](f, out_of[1], (i - (n - out_of[2]) + 0.5) / (2 * out_of[2]))
            run.stdin.write((np.clip(f, 0, 1) * 255 + 0.5).astype(np.uint8).tobytes())
            count += 1
    if run.returncode or count != n:
        tmp.unlink(missing_ok=True)
        raise OSError(f"transition: {count} of {n} frames, ffmpeg returned {run.returncode}")
    tmp.replace(out)
