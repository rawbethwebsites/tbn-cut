"""Speaker cutout for "graphics behind the speaker".

Cuts the person out of every frame of cut.mp4 with MediaPipe's selfie segmenter (local, CPU) and writes
person.webm: the same footage with a transparent background (VP9 + alpha). The edit composition draws it
above the graphics and below the captions, with the same camera moves as the footage, so anything placed
around her head sits behind her instead of over her face.

    python -m tbncut.matte <cut.mp4>      # writes person.webm beside it
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

MODEL = Path.home() / ".ai-video-editor/models/selfie_segmenter.tflite"
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_segmenter/"
             "float16/latest/selfie_segmenter.tflite")
WORK_SIZE = (540, 960)   # segment at half size: plenty for a full-body vertical shot, 4x faster
SMOOTH = 0.6             # how much of the last frame's mask to keep: steadies the outline between frames
EDGE_LO, EDGE_HI = 0.35, 0.75  # confidence ramp that becomes the soft alpha edge


def _segmenter():
    import mediapipe as mp  # noqa: F401  (loaded here: only edits that ask for a cutout pay for it)
    from mediapipe.tasks import python as mpt
    from mediapipe.tasks.python import vision
    if not MODEL.exists():
        MODEL.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["curl", "-fsSL", "-o", str(MODEL), MODEL_URL], check=True)
    opts = vision.ImageSegmenterOptions(base_options=mpt.BaseOptions(model_asset_path=str(MODEL)),
                                        output_confidence_masks=True)
    return vision.ImageSegmenter.create_from_options(opts)


def _alpha(conf: np.ndarray, prev: np.ndarray | None, size: tuple[int, int]) -> np.ndarray:
    """Confidence mask -> steady, soft-edged alpha at full size (0-255)."""
    m = conf if prev is None else SMOOTH * prev + (1 - SMOOTH) * conf
    a = np.clip((m - EDGE_LO) / (EDGE_HI - EDGE_LO), 0, 1)
    a = cv2.GaussianBlur(cv2.resize(a, size, interpolation=cv2.INTER_LINEAR), (0, 0), 2.0)
    return (a * 255).astype(np.uint8), m


def make_person(cut: Path, out: Path | None = None) -> Path:
    """cut.mp4 -> person.webm (transparent outside the speaker). Cached: skipped when newer than the cut."""
    import mediapipe as mp
    cut = Path(cut)
    out = out or cut.with_name("person.webm")
    if out.exists() and out.stat().st_mtime >= cut.stat().st_mtime:
        return out
    cap = cv2.VideoCapture(str(cut))
    if not cap.isOpened():
        raise RuntimeError(f"cutout: can't open {cut}")
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    tmp = out.with_suffix(".part.webm")
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}",
                            "-r", f"{fps:g}", "-i", "-", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0",
                            "-crf", "28", "-row-mt", "1", "-deadline", "realtime", "-cpu-used", "8", "-auto-alt-ref", "0",
                            str(tmp)], stdin=subprocess.PIPE)
    seg, prev, n = _segmenter(), None, 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            small = cv2.resize(rgb, WORK_SIZE, interpolation=cv2.INTER_AREA)
            conf = seg.segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=small)).confidence_masks[0].numpy_view()
            alpha, prev = _alpha(conf.astype(np.float32), prev, (w, h))
            enc.stdin.write(np.dstack([rgb, alpha]).tobytes())
            n += 1
    finally:
        cap.release()
        seg.close()
        enc.stdin.close()
        enc.wait()
    if enc.returncode != 0 or n == 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"cutout: encoding failed after {n} frames")
    tmp.replace(out)
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(make_person(Path(sys.argv[1])))
