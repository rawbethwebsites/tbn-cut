"""Lyric colours for song teasers, matched to each shot: the artist's outfit, or the scene when the outfit is
black, white or grey. Gemma only says where the clothes are; the colour itself is measured from the pixels."""
import colorsys
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

from . import gemma

FRAME_WIDTH = 384
MIN_COLOURED = 0.12      # share of pixels that must be clearly coloured for a region to count as "colourful"
SAT_FLOOR, VAL_FLOOR = 0.28, 0.22
HUE_BINS = 24
# Readable on a moving picture with a dark text shadow: vivid, bright, never pastel or muddy.
OUT_SAT, OUT_VAL = (0.62, 0.95), (0.88, 1.0)
FALLBACK = "#FFD23F"     # warm yellow when a shot has no colour at all (night, black and white)

BOX_SCHEMA = {"type": "object", "properties": {"person": {"type": "boolean"},
                                               "box": {"type": "array", "items": {"type": "integer"}}},
              "required": ["person", "box"]}


def frame_at(video: Path, t: float, out: Path) -> Path:
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1",
                        "-vf", f"scale={FRAME_WIDTH}:-2", "-q:v", "3", str(out)], check=True)
    return out


def outfit_box(img: Path) -> tuple[float, float, float, float] | None:
    """(x0, y0, x1, y1) as 0-1 of the main person's clothes, or None when nobody is in the shot."""
    prompt = ("Is there a person in this frame (the artist)? If so, give the box around the clothes they are wearing "
              "(top and trousers or dress; not the face, not the background), as [x0, y0, x1, y1] in 0-1000 of the "
              'image width and height. Reply as JSON {"person": true or false, "box": [x0, y0, x1, y1]}.')
    try:
        r = gemma.ask(prompt, [img.read_bytes()], BOX_SCHEMA)
    except Exception as e:
        print(f"colour: Gemma couldn't find the outfit in {img.name} ({e}), using the whole frame")
        return None
    b = r.get("box") or []
    if not r.get("person") or len(b) != 4:
        return None
    x0, y0, x1, y1 = (max(0, min(1000, int(v))) / 1000 for v in b)
    if x1 - x0 < 0.05 or y1 - y0 < 0.05:
        return None
    return x0, y0, x1, y1


def dominant_colour(rgb: np.ndarray) -> tuple[float, float, float] | None:
    """HSV of the main colour in an (n, 3) 0-255 pixel array, or None when it's mostly black/white/grey.
    The hue with the most clearly coloured pixels wins; its median saturation and brightness come with it."""
    if len(rgb) == 0:
        return None
    hsv = np.array([colorsys.rgb_to_hsv(*(p / 255.0)) for p in rgb[:: max(1, len(rgb) // 6000)]])
    coloured = hsv[(hsv[:, 1] >= SAT_FLOOR) & (hsv[:, 2] >= VAL_FLOOR)]
    if len(coloured) < MIN_COLOURED * len(hsv):
        return None
    bins = np.minimum((coloured[:, 0] * HUE_BINS).astype(int), HUE_BINS - 1)
    counts = np.bincount(bins, weights=coloured[:, 1], minlength=HUE_BINS)
    counts = counts + 0.5 * (np.roll(counts, 1) + np.roll(counts, -1))  # neighbouring hues count a bit: red wraps
    top = int(np.argmax(counts))
    near = coloured[np.abs(((bins - top + HUE_BINS // 2) % HUE_BINS) - HUE_BINS // 2) <= 1]
    hue = float(np.angle(np.exp(2j * np.pi * near[:, 0]).mean()) / (2 * np.pi)) % 1.0
    return hue, float(np.median(near[:, 1])), float(np.median(near[:, 2]))


def readable(h: float, s: float, v: float) -> str:
    """The same hue, pushed vivid and bright enough to read over video."""
    s = min(max(s, OUT_SAT[0]), OUT_SAT[1])
    v = min(max(v, OUT_VAL[0]), OUT_VAL[1])
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    return "#{:02X}{:02X}{:02X}".format(round(r * 255), round(g * 255), round(b * 255))


def shot_colour(video: Path, t: float, cache: Path) -> dict:
    """{"hex", "from": "outfit" | "scene" | "none"} for the frame at t (cached per clip and time)."""
    key = f"{t:.2f}"
    known = json.loads(cache.read_text()) if cache.exists() else {}
    if key in known:
        return known[key]
    img = frame_at(video, t, cache.parent / "colour_frames" / f"{key}.jpg")
    px = np.asarray(Image.open(img).convert("RGB"), dtype=np.float32)
    H, W = px.shape[:2]
    out = {"hex": FALLBACK, "from": "none"}
    box = outfit_box(img)
    if box:
        x0, y0, x1, y1 = int(box[0] * W), int(box[1] * H), int(box[2] * W), int(box[3] * H)
        c = dominant_colour(px[y0:y1, x0:x1].reshape(-1, 3))
        if c:
            out = {"hex": readable(*c), "from": "outfit"}
    if out["from"] == "none":
        c = dominant_colour(px.reshape(-1, 3))
        if c:
            out = {"hex": readable(*c), "from": "scene"}
    known[key] = out
    cache.write_text(json.dumps(known, indent=2))
    return out


def colour_words(words: list[dict], cuts: list[float], colours: list[str]) -> list[dict]:
    """Each word takes the colour of the shot it starts in. cuts: shot boundaries [0, ..., total]."""
    out = []
    for w in words:
        k = max(0, min(len(colours) - 1, int(np.searchsorted(cuts, w["s"], side="right")) - 1))
        out.append({**w, "c": colours[k]})
    return out
