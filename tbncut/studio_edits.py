"""The simple editor's four buttons, as pure functions: longer, remove, swap (undo is a list of earlier versions).

A shot is {"clip", "cs", "n", "zoom", "colour", "raw"}: the clip's file name, where it starts in that clip (seconds),
its length in frames, and, while its picture is still the one in the finished cut, where that is ("raw").
The song and lyrics never move, so every edit keeps the total length: what one shot gains, its neighbour gives up.
Every function returns a new list and leaves the old one alone.
"""
from typing import Callable

from .teaser_shots import RETRY_GAP, shot_score

FPS = 30
END_MARGIN = 0.1         # seconds of a clip's end left unused: the last frames don't always decode
MIN_SHOTS = 2
SWAP_STEP = 0.25
CHECKED_BONUS = 0.2      # a moment the shot check already passed beats an unchecked one that scores about the same
SPREAD = 0.08            # each time a clip is already in the video, its other moments lose this much


class EditError(ValueError):
    """Something the person asked for can't be done; the message is shown to them as is."""


def starts(shots: list[dict]) -> list[int]:
    """Frame where each shot starts, then the total."""
    out = [0]
    for s in shots:
        out.append(out[-1] + s["n"])
    return out


def _span(shot: dict) -> tuple[float, float]:
    return shot["cs"], shot["cs"] + shot["n"] / FPS


def _trim(shot: dict, frames: int, at_start: bool) -> dict:
    """Shorter by `frames`. The picture stays the same, so a shot from the finished cut still comes from there."""
    raw = shot.get("raw")
    if raw:
        raw = {"a": raw["a"] + (frames if at_start else 0), "n": max(1, raw["n"] - frames)}
    return {**shot, "cs": round(shot["cs"] + (frames / FPS if at_start else 0), 3), "n": shot["n"] - frames, "raw": raw}


def _grow(shot: dict, frames: int, at_start: bool, dur: float) -> dict:
    """Longer by `frames` at that end, or as near to it as the clip has footage for."""
    n = shot["n"] + frames
    latest = dur - END_MARGIN - n / FPS
    if latest < 0:
        raise EditError("There isn't enough video in this clip to make the shot longer.")
    cs = shot["cs"] - (frames / FPS if at_start else 0)
    return {**shot, "cs": round(min(max(cs, 0.0), latest), 3), "n": n, "raw": None}


def _beat_away(at: int, beat: float, beats: int) -> int:
    """The frame `beats` beats from the one at `at`, on the song's own (half-)beat grid."""
    return round((round(2 * at / beat) / 2 + beats) * beat)


def _check(shots: list[dict], i: int) -> None:
    if not 0 <= i < len(shots):
        raise EditError("Pick a shot first.")


def longer(shots: list[dict], i: int, beat: float, dur: float) -> list[dict]:
    """Shot i one beat longer, taken from the next shot, else from the one before."""
    _check(shots, i)
    at, shortest = starts(shots), round(beat / 2) - 1
    out = list(shots)
    if i + 1 < len(shots):
        take = _beat_away(at[i + 1], beat, 1) - at[i + 1]
        if shots[i + 1]["n"] - take >= shortest:
            out[i], out[i + 1] = _grow(shots[i], take, False, dur), _trim(shots[i + 1], take, True)
            return out
    if i > 0:
        take = at[i] - _beat_away(at[i], beat, -1)
        if shots[i - 1]["n"] - take >= shortest:
            out[i - 1], out[i] = _trim(shots[i - 1], take, False), _grow(shots[i], take, True, dur)
            return out
    raise EditError("The shots next to this one are too short to give it more time. Remove one of them instead.")


def remove(shots: list[dict], i: int, dur_of: Callable[[str], float]) -> list[dict]:
    """Shot i gone. The shorter neighbour fills its time, or the other one when its clip has no more footage."""
    _check(shots, i)
    if len(shots) <= MIN_SHOTS:
        raise EditError("A video needs at least two shots.")
    beside = sorted((k for k in (i - 1, i + 1) if 0 <= k < len(shots)), key=lambda k: shots[k]["n"])
    problem = None
    for k in beside:
        try:
            grown = _grow(shots[k], shots[i]["n"], k > i, dur_of(shots[k]["clip"]))
        except EditError as e:
            problem = problem or e
            continue
        return [grown if j == k else s for j, s in enumerate(shots) if j != i]
    raise problem


def _overlaps(a: tuple[float, float], b: tuple[float, float]) -> bool:
    return a[0] < b[1] and a[1] > b[0]


def swap(shots: list[dict], i: int, clips: list[dict], turned_down: list[dict]) -> list[dict]:
    """Shot i replaced by the best moment that isn't in the video and wasn't swapped away before.
    clips: [{"name", "dur", "motion", "look", "checks": [{"span", "ok"}]}]. Neighbouring clips only as a last resort."""
    _check(shots, i)
    length = shots[i]["n"] / FPS
    beside = {shots[k]["clip"] for k in (i - 1, i + 1) if 0 <= k < len(shots)}
    others = [s for k, s in enumerate(shots) if k != i]
    best = None
    for c in clips:
        near = [_span(s) for s in [*shots, *turned_down] if s["clip"] == c["name"]]
        gone = [(a - RETRY_GAP, z + RETRY_GAP) for a, z in near]  # a second either side looks like the same shot
        gone += [k["span"] for k in c["checks"] if not k["ok"]]
        passed = [k["span"] for k in c["checks"] if k["ok"]]
        cost = SPREAD * sum(s["clip"] == c["name"] for s in others)
        for k in range(int(max(0.0, c["dur"] - END_MARGIN - length) / SWAP_STEP) + 1):
            t = k * SWAP_STEP
            if t + length > c["dur"] - END_MARGIN or any(_overlaps((t, t + length), g) for g in gone):
                continue
            good = CHECKED_BONUS if any(_overlaps((t, t + length), p) for p in passed) else 0.0
            rank = (c["name"] not in beside, shot_score(c, t, length) + good - cost)
            if best is None or rank > best[0]:
                best = (rank, c["name"], t)
    if best is None:
        raise EditError("There are no other good moments left in these clips.")
    return [{**s, "clip": best[1], "cs": round(best[2], 3), "raw": None, "colour": None} if k == i else s
            for k, s in enumerate(shots)]
