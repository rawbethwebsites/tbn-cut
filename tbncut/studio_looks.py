"""Colour for the simple editor: shots from different days brought closer together, then one look over all of them.

Order matters, and it's the same as in any grade: correct first (light, then colour cast), style last."""
import subprocess
from functools import lru_cache
from pathlib import Path

import numpy as np

# id: (name, ffmpeg filter). "" = only matched.
LOOKS = {
    "matched": ("Matched", ""),
    "warm": ("Warm film", "curves=r='0/0.025 0.5/0.53 1/1':g='0/0.02 0.5/0.505 1/0.985':b='0/0.045 0.5/0.465 1/0.91',eq=contrast=1.05:saturation=1.04"),
    "cool": ("Cool night", "colorbalance=rs=-0.07:gs=0.01:bs=0.08:rm=-0.03:bm=0.03:rh=0.03:bh=-0.02,eq=contrast=1.07:saturation=0.94"),
    "punchy": ("Punchy", "eq=contrast=1.13:saturation=1.2"),
    "mono": ("Black & white", "hue=s=0,eq=contrast=1.15"),
}
AS_FILMED = "As filmed"
SAMPLE = (54, 96)
SAMPLES = 5
LIGHT_SHARE, CAST_SHARE = 0.35, 0.5       # how far a shot moves toward the others: a night shot must stay night
LIGHT_LIMIT, CAST_LIMIT = (0.85, 1.18), 0.08
MIN_NEUTRAL = 0.08                        # share of greyish pixels needed to judge a colour cast at all


@lru_cache(maxsize=512)
def tone(piece: Path) -> tuple[float, float, float] | None:
    """(middle brightness, red against green, blue against green); the last two are 1 when nothing grey is in shot."""
    w, h = SAMPLE
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(piece), "-vf", f"thumbnail=4,scale={w}:{h},format=rgb24", "-frames:v", str(SAMPLES),
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return measure(np.frombuffer(raw, np.uint8).reshape(-1, 3) / 255.0)


def measure(rgb: np.ndarray) -> tuple[float, float, float]:
    light = rgb @ [0.2126, 0.7152, 0.0722]
    top = rgb.max(1)
    grey = rgb[(top - rgb.min(1) < 0.22 * top) & (light > 0.12) & (light < 0.92)]
    if len(grey) < MIN_NEUTRAL * len(rgb):
        return float(np.median(light)), 1.0, 1.0
    r, g, b = grey.mean(0)
    return float(np.median(light)), float(r / g), float(b / g)


def match(own: tuple, others: list[tuple]) -> str:
    """The filter that brings one shot part of the way to the middle of them all."""
    light, red, blue = (float(np.median([t[k] for t in others])) for k in range(3))
    lo, hi = (max(0.02, min(0.98, x)) for x in (own[0], light))
    gamma = (np.log(lo) / np.log(hi)) ** LIGHT_SHARE  # >1 brightens
    gamma = min(LIGHT_LIMIT[1], max(LIGHT_LIMIT[0], gamma))
    r, b = (min(1 + CAST_LIMIT, max(1 - CAST_LIMIT, (to / at) ** CAST_SHARE)) for to, at in ((red, own[1]), (blue, own[2])))
    keep = 1 / (0.2126 * r + 0.7152 + 0.0722 * b)  # the cast changes, the brightness doesn't
    return f"colorchannelmixer=rr={r * keep:.4f}:gg={keep:.4f}:bb={b * keep:.4f},eq=gamma={gamma:.4f}"


def grades(look: str, pieces: list[Path]) -> list[str]:
    """One filter per shot; empty ones when the video stays as it was filmed."""
    if not look:
        return [""] * len(pieces)
    tones = [tone(p) for p in pieces]
    return [",".join(x for x in (match(t, tones), LOOKS[look][1]) if x) for t in tones]
