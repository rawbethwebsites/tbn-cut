"""The long-take edit look: long wide takes, nothing cropped or sped up, no graphics.

    python -m tbncut.roblook <folder> --out <dir>

1. Every clip is scored in 14-second windows: action (Gemma + movement) and how much is said.
2. The best window of the best clips, at most 4, about 50 s, in the order they were filmed. shots.json keeps the
   picks: fix it by hand and run again to rebuild from it.
3. Hard cuts, full frame, a cool film grade.
4. Real room sound only, every shot at the same level; small yellow-glow captions while people speak.
5. Lifting sets show at most 2 reps and cut on the action: each opens on a push going up and ends at
   the top of the next one (vertical optical flow). Boxing shots end mid-punch. Boxing shots (shots.json "kind": "boxing") keep their length. "crop": [x, y, w, h] in
   shots.json frames one shot (e.g. to lose a head at the bottom of the frame).
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import edit, transcribe, workout

ROOT = Path(__file__).resolve().parent.parent
FONT = ROOT / "motion" / "public" / "fonts" / "Poppins-ExtraBold.ttf"
BOXING_LIFT_DB = 3.5
ROOM_LUFS = -20.0  # each shot is brought here before the master
GRADE = "eq=contrast=1.1:saturation=0.8:brightness=-0.02,colorbalance=rs=-0.06:gs=0.01:bs=0.07:rh=-0.03:bh=0.05"
WINDOW, MAX_SHOTS, TARGET = 14.0, 4, 50.0
MAX_REPS = 2
MAX_SET_SECONDS = 7.0  # two reps, even slow ones, never run longer than this
FLOW_FADE = 0.12  # seconds of sound overlap at every cut, so the room never stops dead
MIN_WORDS = 20  # fewer spoken words than this in the picks = a song, not the room
VIDEO_EXT = {".mp4", ".mov", ".m4v"}


def clean(words: list[dict]) -> list[dict]:
    """Whisper invents words over gym noise: keep the confident ones and drop its stuck repeats."""
    out = []
    for w in words:
        if w.get("p", 1) < 0.55:
            continue
        if len(out) >= 2 and all(o["w"].lower() == w["w"].lower() for o in out[-2:]):
            continue
        out.append(w)
    return out


def action_at(look: dict, t: float) -> float:
    frames = look.get("frames") or []
    if not frames:
        return 0.5
    k = min(int(t / 2), len(frames) - 1)
    f = frames[k]
    return (f.get("score", 5) if isinstance(f, dict) else f) / 10


def best_window(video: Path, shared: Path) -> dict | None:
    dur = edit.probe(video)["dur"]
    if dur < WINDOW + 3:
        return None
    motion = workout.motion_curve(video, shared / "motion.json")
    look = workout.look(video, shared)
    words = clean(transcribe.transcribe(video, shared / "words.json"))
    best = None
    t = 2.0
    while t + WINDOW < dur - 1:
        part = motion[int(t * 5):int((t + WINDOW) * 5)] or [0]
        said = sum(1 for w in words if t <= w["s"] < t + WINDOW)
        score = sum(part) / len(part) * 0.5 + sum(action_at(look, t + o) for o in (2, 7, 12)) / 3 + min(said, 25) / 25
        if not best or score > best["score"]:
            best = {"clip": video.name, "s": round(t, 2), "e": round(t + WINDOW, 2), "score": round(score, 3), "said": said}
        t += 2.0
    return best


def pick(folder: Path, videos: list[Path], out: Path, log) -> list[dict]:
    cache = out / "shots.json"
    if cache.exists():
        return json.loads(cache.read_text())
    wins = []
    for v in videos:
        log(f"{v.name}: scoring")
        try:
            w = best_window(v, out / v.stem)
        except Exception as e:
            log(f"{v.name}: SKIPPED {type(e).__name__} {e}")
            continue
        if w:
            wins.append(w)
    if not wins:
        raise RuntimeError("no clip is long enough for a long take")
    chosen = sorted(wins, key=lambda w: -w["score"])[:MAX_SHOTS]
    extra = max(0.0, (TARGET - WINDOW * len(chosen)) / len(chosen))  # few clips: let each run longer
    for w in chosen:
        w["e"] = round(min(w["e"] + extra, edit.probe(folder / w["clip"])["dur"] - 0.5), 2)
    chosen.sort(key=lambda w: w["clip"])
    cache.write_text(json.dumps(chosen, indent=1))
    return chosen


def rep_peaks(motion: list[float], s: float, e: float) -> list[float]:
    """Absolute times of each rep's peak effort between s and e."""
    w0 = max(0.0, s - 4)
    return [w0 + p for p in workout.rep_times(motion, w0, e + 4) if s <= w0 + p < e]


def two_reps(motion: list[float], s: float, e: float) -> tuple[float, float, int]:
    """Trim [s, e] to at most MAX_REPS whole reps, from the bottom of one rep to the bottom after the last one."""
    peaks = rep_peaks(motion, s, e)
    if len(peaks) < 2:
        return s, min(e, s + 5.0), len(peaks)  # no clear rhythm: a short take, never a long run of reps
    best = max(range(len(peaks) - 1), key=lambda i: sum(motion[int(peaks[i] * 5):int(peaks[i + 1] * 5) + 1]))  # the strongest pair
    period = float(np.median(np.diff(peaks)))
    gap = min(peaks[best + 1] - peaks[best], period * 1.3)  # two peaks far apart are not neighbours: missed reps sit between
    a = max(s, peaks[best] - gap * 0.45)
    b = min(e, a + min(gap * 1.9, MAX_SET_SECONDS))
    while len(rep_peaks(motion, a, b)) > MAX_REPS and b - a > gap:  # the rhythm is uneven: pull the ends in until it reads as 2
        a, b = a + 0.1, b - 0.1
    return round(a, 2), round(b, 2), len(rep_peaks(motion, a, b))


def vertical_flow(video: Path, s: float, e: float, box: list[int] | None, fps: int = 15) -> np.ndarray:
    """Mean up/down movement (pixels a frame, negative = up) inside box, fps times a second."""
    import cv2
    x, y, w, h = box or (378, 540, 756, 1600)
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{s:.2f}", "-to", f"{e:.2f}", "-i", str(video), "-an",
                          "-vf", f"fps={fps},crop={w}:{h}:{x}:{y},scale=120:-2,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    hh = round(120 * h / w / 2) * 2
    n = len(raw) // (120 * hh)
    fr = np.frombuffer(raw[:n * 120 * hh], np.uint8).reshape(n, hh, 120)
    vy = [0.0]
    for i in range(1, n):
        flow = cv2.calcOpticalFlowFarneback(fr[i - 1], fr[i], None, 0.5, 2, 9, 2, 5, 1.1, 0)
        moving = np.abs(flow[..., 1]) > 0.4
        vy.append(float(flow[..., 1][moving].mean()) if moving.sum() > 20 else 0.0)
    return np.convolve(np.array(vy), np.ones(3) / 3, "same")


def pushes(vy: np.ndarray, s: float, fps: int = 15, thr: float = 0.35, min_len: float = 0.25) -> list[tuple[float, float]]:
    """(start, end) of every upward push: the weight going up, from the first frame of the drive to the lockout."""
    out, start = [], None
    for i, v in enumerate(list(vy) + [0.0]):
        if v < -thr and start is None:
            start = i
        elif v >= -thr * 0.4 and start is not None:
            if (i - start) / fps >= min_len:
                out.append((round(s + start / fps, 2), round(s + i / fps, 2)))
            start = None
    return out


def two_pushes(ups: list[tuple[float, float]]) -> tuple[float, float] | None:
    """Open on a push going up, end at the top of the next one: 2 reps, cut on the action at both ends."""
    if len(ups) < 2:
        return None
    k = max(range(len(ups) - 1), key=lambda i: ups[i][1] - ups[i][0] + ups[i + 1][1] - ups[i + 1][0])
    return ups[k][0], ups[k + 1][1]


def check_reps(shots: list[dict], motion_of) -> None:
    """Refuse an edit where a lifting set shows more than MAX_REPS reps."""
    for sh in shots:
        if sh.get("kind") == "boxing":
            continue
        n = sh["reps"] if "reps" in sh else len(rep_peaks(motion_of(sh["clip"]), sh["s"], sh["e"]))
        if n > MAX_REPS:
            raise ValueError(f"{sh['clip']} {sh['s']}-{sh['e']}: {n} reps shown, the limit is {MAX_REPS}")


def lufs(video: Path, s: float, e: float) -> float:
    out = subprocess.run(["ffmpeg", "-nostdin", "-ss", f"{s:.2f}", "-to", f"{e:.2f}", "-i", str(video), "-vn", "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    vals = [float(l.split("I:")[1].split()[0]) for l in out.splitlines() if l.strip().startswith("I:")]
    return vals[-1] if vals and vals[-1] > -70 else ROOM_LUFS


def punch_times(video: Path, s: float, e: float, sr: int = 8000) -> list[float]:
    """Bag hits by their low thud: absolute times."""
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", str(s), "-to", str(e), "-i", str(video), "-vn", "-ac", "1", "-ar", str(sr),
                          "-af", "highpass=f=60,lowpass=f=900", "-f", "s16le", "-"], capture_output=True).stdout
    a = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    hop = sr // 100
    env = np.sqrt(np.convolve(a * a, np.ones(hop) / hop, "same"))[::hop]
    med = np.median(env) + 1e-5
    return [round(s + i / 100, 2) for i in range(15, len(env) - 15) if env[i] == env[i - 15:i + 16].max() and env[i] > med * 3]


def caption_png(text: str, path: Path) -> None:
    font = ImageFont.truetype(str(FONT), 52)
    img = Image.new("RGBA", (1080, 240), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w = d.textlength(text, font=font)
    x, y = (1080 - min(w, 1000)) / 2, 90
    d.text((x, y), text, font=font, fill=(255, 225, 60, 255))
    glow = img.filter(ImageFilter.GaussianBlur(14))
    out = Image.alpha_composite(glow, glow)
    out = Image.alpha_composite(out, img)
    ImageDraw.Draw(out).text((x, y), text, font=font, fill=(255, 250, 210, 255))
    out.save(path)


def phrases(shots: list[dict], out: Path) -> list[dict]:
    res, t0 = [], 0.0
    for s in shots:
        words = clean(json.loads((out / Path(s["clip"]).stem / "words.json").read_text()))
        ws = [w for w in words if s["s"] <= w["s"] < s["e"]]
        for i in range(0, len(ws), 4):
            g = ws[i:i + 4]
            start = t0 + g[0]["s"] - s["s"]
            res.append({"s": round(start, 2), "e": round(min(t0 + g[-1]["e"] - s["s"] + 0.15, start + 2.5), 2),
                        "text": " ".join(w["w"] for w in g).upper().replace(",", "").replace(".", "")})
        t0 += s["e"] - s["s"]
    return res


def render(folder: Path, shots: list[dict], out: Path, final: Path, log) -> Path:
    motion_of = lambda clip: workout.motion_curve(folder / clip, out / Path(clip).stem / "motion.json")
    for sh in shots:
        if sh.get("kind") == "boxing":
            punches = [t for t in punch_times(folder / sh["clip"], sh["s"], sh["e"]) if t > sh["s"] + 2]
            if punches:  # end with the glove going out, just before it lands
                sh["e"] = round(punches[-1] - 0.08, 2)
            log(f"{sh['clip']}: boxing, ends mid-punch at {sh['e']}")
            continue
        if "reps" in sh:  # counted by eye in shots.json: keep the cut as given
            log(f"{sh['clip']}: {sh['reps']} rep(s) by eye, {sh['s']}-{sh['e']}")
            continue
        ups = pushes(vertical_flow(folder / sh["clip"], sh["s"], sh["e"], sh.get("box")), sh["s"])
        cut = two_pushes(ups)
        if cut:
            sh["s"], sh["e"] = cut
            sh["reps"] = sum(1 for u in ups if u[0] >= cut[0] - 0.01 and u[1] <= cut[1] + 0.01)
            log(f"{sh['clip']}: {sh['reps']} push(es) counted, {sh['s']}-{sh['e']} (opens on a push, ends at lockout)")
        else:
            sh["s"], sh["e"], n = two_reps(motion_of(sh["clip"]), sh["s"], sh["e"])
            log(f"{sh['clip']}: no clear pushes, rhythm says {n} rep(s), {sh['s']}-{sh['e']}")
    check_reps(shots, motion_of)
    said = sum(s.get("said", 0) for s in shots)
    talk = said >= MIN_WORDS
    inputs, chains, labels = [], [], []
    for k, s in enumerate(shots):
        inputs += ["-ss", str(s["s"]), "-to", str(s["e"]), "-i", str(folder / s["clip"])]
        frame = "crop={}:{}:{}:{},".format(*s["crop"][2:], *s["crop"][:2]) if s.get("crop") else ""
        d = s["e"] - s["s"]
        chains.append(f"[{k}:v]{frame}scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,setsar=1,format=yuv420p[v{k}]")
        gain = ROOM_LUFS - lufs(folder / s["clip"], s["s"], s["e"])  # every shot at the same level, so the sound never jumps at a cut
        lift = BOXING_LIFT_DB if s.get("kind") == "boxing" else 0.0  # punches come with silent gaps between them, which read as quiet
        chains.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,volume={max(-12, min(18, gain)):.1f}dB,"
                      f"acompressor=threshold=0.02:ratio=6:attack=1:release=120:knee=4,loudnorm=I=-17:TP=-1.5:LRA=5,aresample=48000,volume={lift}dB,"
                      f"afade=t=in:d={FLOW_FADE},afade=t=out:st={d - FLOW_FADE:.2f}:d={FLOW_FADE}[a{k}]")
        labels.append(f"[v{k}][a{k}]")
    n = len(shots)
    chains.append(f"{''.join(labels)}concat=n={n}:v=1:a=1[vc][ac]")
    chains.append(f"[vc]{GRADE}[graded]")
    last, idx = "graded", n
    caps = phrases(shots, out) if talk else []
    for k, c in enumerate(caps):
        png = out / f"cap{k}.png"
        caption_png(c["text"], png)
        inputs += ["-i", str(png)]
        chains.append(f"[{last}][{idx}:v]overlay=0:880:enable='between(t,{c['s']},{c['e']})'[c{k}]")
        last, idx = f"c{k}", idx + 1
    total = sum(s["e"] - s["s"] for s in shots)
    # This look uses the real sound of the room: no music bed.
    chains.append("[ac]highpass=f=60,lowpass=f=9000,alimiter=limit=0.8:attack=8:release=200:level=false,"
                  "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=192000,alimiter=limit=0.8:attack=8:release=200:level=false,aresample=48000[a]")
    log(f"{n} shots, {total:.1f}s, room sound, {len(caps)} captions")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(chains), "-map", f"[{last}]", "-map", "[a]",
                    "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-pix_fmt", "yuv420p", "-color_range", "tv",
                    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(final)], check=True)
    return final


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    folder, out = Path(a.folder), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log = lambda m: print(m, flush=True)
    videos = sorted(p for p in folder.iterdir() if p.suffix.lower() in VIDEO_EXT and not p.name.startswith("."))
    shots = pick(folder, videos, out, log)
    final = render(folder, shots, out, out / f"{folder.name} - Rob look.mp4", log)
    log(f"done -> {final.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
