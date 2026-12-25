"""Song teasers: rating clips, picking a shot for every cut, and checking each shot before it's used.

"Gemma" below is whichever local vision model TBN_CUT_VISION_MODEL names.
1. Look: Gemma rates a still every 2 s of every clip (up to MAX_LOOK_FRAMES; very long clips are spread out).
2. Pick: per cut, the moments with the best movement x look, never the clip just used, spread over the folder.
3. Check: before a shot is used Gemma sees 3 frames from inside it (start, middle, end) and says what is in them;
   judge() decides. Asked for a plain yes or no it passed walls, legs and backs of heads as "clear and
   well-framed". A turned-down shot is replaced by the next-best moment.
"""
import bisect
import json
import re
import subprocess
from pathlib import Path
from typing import Callable

import numpy as np

from PIL import Image

from . import gemma

MOTION_FPS = 5.0
MAX_LOOK_FRAMES = 180    # every 2 s for clips up to 6 minutes; a 12-minute clip still gets one every 4 s
MIN_SHOT_SCORE = 0.2
CHECK_TRIES = 12         # moments tried per cut before taking the best one unchecked
RETRY_GAP = 1.5          # seconds around a turned-down moment to skip too: half a second later looks the same
CHECK_EDGE = 0.1         # seconds in from each end of the shot for the first and last check frames

LOOK_SCHEMA = {"type": "object", "properties": {"scores": {"type": "array", "items": {"type": "integer"}}}, "required": ["scores"]}
GOOD_SUBJECTS = ("face", "full_body", "crowd", "vehicle", "place")
SUBJECTS = (*GOOD_SUBJECTS, "blocked_view", "back_of_head", "body_part", "nothing")
MIN_STRENGTH = 8         # out of 10. On a reviewed teaser qwen9b gave the good shots 8 and the poor ones 7 or less
MIN_SHARPNESS = 12.0     # real frames measured 14.5 and up; smeared by 5% of their width, about 10
MOTION_WEIGHT = 0.25     # people crossing the frame is movement too, so how a shot looks counts for more
CHECK_SCHEMA = {"type": "object", "properties": {
    "subject": {"type": "string", "enum": list(SUBJECTS)},
    "in_mouth_or_hand": {"type": "string"}, "smoking": {"type": "boolean"},
    "strength": {"type": "integer"}, "reason": {"type": "string"}},
    "required": ["subject", "in_mouth_or_hand", "smoking", "strength", "reason"]}

Check = Callable[[dict, float, float], dict]


def _model_slug() -> str:
    return re.sub(r"[^a-z0-9]+", "-", gemma.MODEL.lower()).strip("-")


# ---------- look ----------

def shot_look(video: Path, shared: Path) -> list[dict]:
    """Gemma: 1-10 per frame (every 2 s) for how good the frame looks in a music teaser. [{"t", "v"}], by time."""
    cache = shared / f"teaser_look_v2-{_model_slug()}.json"  # another model gets its own scores
    if cache.exists():
        return json.loads(cache.read_text())
    fr = gemma.frames(video, shared / "frames")
    if len(fr) > MAX_LOOK_FRAMES:
        fr = [fr[round(i * (len(fr) - 1) / (MAX_LOOK_FRAMES - 1))] for i in range(MAX_LOOK_FRAMES)]
    scores = []
    for i in range(0, len(fr), 9):
        chunk = fr[i:i + 9]
        prompt = (f"This grid shows {len(chunk)} numbered frames from footage for a music artist's song teaser "
                  "(music video, studio, behind the scenes or live show), in time order. Score each frame 1-10 for how "
                  "good it would look in a short, hype teaser: high for the artist performing or singing, a strong pose, "
                  "a crowd, striking light or colour, a clear and well-framed subject, real energy. Low for blurry or "
                  "dark frames, people standing around, setting up gear, empty rooms, screens or on-screen text. "
                  f'Reply as JSON {{"scores": [{len(chunk)} integers]}}.')
        try:
            s = gemma.ask(prompt, [gemma._sheet([p for _, p in chunk])], LOOK_SCHEMA).get("scores", [])
        except Exception as e:
            print(f"{video.name}: Gemma didn't score frames {i + 1}-{i + len(chunk)} ({e}), counting them as average")
            s = []
        scores += [max(1, min(10, int(v))) for v in (list(s) + [5] * len(chunk))[:len(chunk)]]
    out = [{"t": t, "v": v} for (t, _), v in zip(fr, scores)]
    cache.write_text(json.dumps(out))
    return out


def shot_score(clip: dict, t: float, length: float) -> float:
    """0-1: movement over the shot and Gemma's look at the nearest rated frame."""
    mot = clip["motion"]
    a, z = int(t * MOTION_FPS), int((t + length) * MOTION_FPS)
    m = float(np.mean(mot[a:z])) if z > a and a < len(mot) else 0.0
    looks = clip["look"]
    if not looks:
        return MOTION_WEIGHT * m + (1 - MOTION_WEIGHT) * 0.5
    times = clip.get("_look_t") or [f["t"] for f in looks]
    mid = t + length / 2
    i = bisect.bisect_left(times, mid)
    near = min((j for j in (i - 1, i) if 0 <= j < len(looks)), key=lambda j: abs(times[j] - mid))
    return MOTION_WEIGHT * m + (1 - MOTION_WEIGHT) * looks[near]["v"] / 10


# ---------- check ----------

def _frames_inside(video: Path, t: float, length: float, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for k, at in enumerate((t + CHECK_EDGE, t + length / 2, t + length - CHECK_EDGE)):
        p = out_dir / f"{t:.2f}-{length:.2f}-{k}.jpg"
        if not p.exists():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at:.3f}", "-i", str(video), "-frames:v", "1",
                            "-vf", "scale=320:-2", "-q:v", "4", str(p)], check=True)
        paths.append(p)
    return paths


def sharpness(frame: Path) -> float:
    """How crisp the sharpest parts of a frame are. By tiles, so a soft background doesn't count against a sharp
    face. Measured, not asked: the model called nearly every sharp frame blurred."""
    im = Image.open(frame).convert("L")
    g = np.asarray(im.resize((320, max(3, round(320 * im.height / im.width)))), dtype=float)
    edges = 4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
    size = 40
    tiles = [edges[y:y + size, x:x + size].std() for y in range(0, max(1, edges.shape[0] - size + 1), size)
             for x in range(0, edges.shape[1] - size + 1, size)]
    return float(np.percentile(tiles, 90))


def judge(seen: dict) -> dict:
    """{"ok", "reason"} from what the model says is in the shot. Anything it leaves out counts against the shot."""
    subject, note = seen.get("subject"), str(seen.get("reason", "")).strip()[:80]
    try:
        strength = int(seen.get("strength", 0))
    except (TypeError, ValueError):
        strength = 0
    problems = [
        (subject not in GOOD_SUBJECTS, f"shows {str(subject or 'nothing').replace('_', ' ')}"),
        (seen.get("smoking") is not False, "shows smoking"),  # never in a video
        (seen.get("blurred") is not False, "blurred"),
        (strength < MIN_STRENGTH, f"weak shot ({strength}/10)"),
    ]
    wrong = [text for is_wrong, text in problems if is_wrong]
    if wrong:
        return {"ok": False, "reason": ", ".join(wrong), "strength": strength if len(wrong) == 1 and strength < MIN_STRENGTH else 0}
    return {"ok": True, "strength": strength, "reason": f"{subject.replace('_', ' ')}, {strength}/10: {note}"}


def check_shot(clip: dict, t: float, length: float) -> dict:
    """{"ok", "reason"}: Gemma's verdict on 3 frames from inside the shot. Cached per clip, time and length.
    When Gemma can't answer the shot passes (marked unchecked) rather than stopping the edit."""
    cache = clip["shared"] / f"teaser_checks_v3-{_model_slug()}.json"
    key = f"{t:.2f}-{length:.2f}"
    known = json.loads(cache.read_text()) if cache.exists() else {}
    if key in known:
        return known[key]
    frames = _frames_inside(clip["video"], t, length, clip["shared"] / "check_frames")
    prompt = ("These are 3 frames (1 = start, 2 = middle, 3 = end) from one short shot for a music artist's song "
              "teaser. Report what is really there. subject: face = a person's face "
              "is visible and turned at least partly to the camera; full_body = a whole person, posing, walking or "
              "performing; crowd; vehicle = a car is the clear subject; place = a striking place; back_of_head = a "
              "person seen from behind and close, or looking down with the face hidden; body_part = only legs, feet, "
              "an arm or a torso; nothing = a wall, floor, ceiling, sky or empty room; blocked_view = someone or "
              "something close to the lens hides most of the person behind it. in_mouth_or_hand: "
              "name what anyone has in their mouth or hand. smoking: true if a cigarette, cigar, joint, vape or shisha "
              "pipe is in anyone's mouth or hand in any frame. strength: 1-10, "
              "how much it would stop someone scrolling (5 = ordinary, 8 = striking). reason: a few words on what is "
              "seen. Reply as JSON.")
    try:
        r = gemma.ask(prompt, [gemma._sheet(frames)], CHECK_SCHEMA)
        r = {**r, "blurred": min(sharpness(f) for f in frames) < MIN_SHARPNESS}
        out = {**judge(r), "seen": r}
    except Exception as e:
        return {"ok": True, "reason": f"unchecked: Gemma didn't answer ({e})", "unchecked": True}
    known[key] = out
    cache.write_text(json.dumps(known, indent=2))
    return out


# ---------- pick ----------

def _candidates(clips: list[dict], length: float, used: dict, last: int | None, step: float) -> list[tuple]:
    """(score, clip, t) for every free moment of this length, best first."""
    out = []
    for c in clips:
        if c["k"] == last and len(clips) > 1:
            continue
        spread = 0.08 * len(used[c["k"]])
        for t in np.arange(0.2, c["dur"] - length - 0.1, step):
            t = float(t)
            if any(t < e and t + length > s for s, e in [*used[c["k"]], *c.get("never", [])]):
                continue
            out.append((shot_score(c, t, length) - spread, c, t))
    out.sort(key=lambda x: -x[0])
    return out


def assign(clips: list[dict], lengths: list[float], check: Check | None = None, step: float = 0.25,
           log: Callable[[str], None] = print) -> list[dict]:
    """One shot per cut length: the best unused moment that passes `check`, never the clip just used, and clips
    used often lose out a little so a mixed folder stays mixed. A turned-down moment rules out the moments
    overlapping it in that clip. clips: [{"k", "dur", "motion", "look", "name", ("video", "shared")}]."""
    for c in clips:
        c["_look_t"] = [f["t"] for f in c["look"]]
    used = {c["k"]: [] for c in clips}
    chosen, last = [], None
    for n, length in enumerate(lengths):
        cands = _candidates(clips, length, used, last, step)
        if not cands or cands[0][0] < MIN_SHOT_SCORE - 0.3:
            raise RuntimeError(f"ran out of usable footage at cut {n + 1} of {len(lengths)}: add more clips")
        pick, verdict, turned_down, spare = None, {"ok": True, "reason": ""}, [], None
        for score, c, t in cands:
            if any(c["k"] == k and t < e and t + length > s for k, s, e in turned_down):
                continue
            if check is None:
                pick = (score, c, t)
                break
            verdict = check(c, t, length)
            if verdict["ok"]:
                pick = (score, c, t)
                break
            turned_down.append((c["k"], t - RETRY_GAP, t + length + RETRY_GAP))
            if verdict.get("strength", 0) > (spare[1] if spare else 0):
                spare = ((score, c, t), verdict["strength"])
            log(f"cut {n + 1}: skipped {c['name']} at {t:.1f}s ({verdict['reason'] or 'not usable'})")
            if len(turned_down) >= CHECK_TRIES:
                break
        if pick is None:  # nothing passed: the strongest shot that was only a bit weak, flagged in edit.json
            rest = next((x for x in cands if not any(x[1]["k"] == k and x[2] < e and x[2] + length > s for k, s, e in turned_down)), None)
            if not spare and not rest:
                raise RuntimeError(f"no usable shot left at cut {n + 1} of {len(lengths)}: add more clips")
            pick, verdict = spare[0] if spare else rest, {"ok": False, "reason": f"no checked shot passed after {len(turned_down)} tries"}
            log(f"cut {n + 1}: using {pick[1]['name']} at {pick[2]:.1f}s anyway ({verdict['reason']})")
        score, c, t = pick
        used[c["k"]].append((t, t + length))
        chosen.append({"src": c["k"], "cs": round(t, 3), "ce": round(t + length, 3), "score": round(score, 2),
                       "words": [], "text": "", "check": verdict.get("reason", ""),
                       "checked": check is not None and verdict["ok"] and not verdict.get("unchecked")})
        last = c["k"]
    return chosen
