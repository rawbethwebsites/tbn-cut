"""The simple editor behind /studio: open a finished teaser, change its shots, watch the result, save a new video.

The teaser it started from is never touched. Edits live beside it in "<teaser> - my edit/", which is also where the
saved video's files go, laid out like any other edit so "My videos" and "Fix text" work on it.
Every shot is kept as its own small video, so one change only remakes that shot.

    python -m tbncut.studio save <teaser folder>
"""
import hashlib
import json
import os
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from . import edit, library, studio_looks, studio_transitions, teaser_color, teaser_shots
from .motion import DEFAULT_STYLE
from .teaser import lyric_lines
from .studio_edits import FPS, EditError, longer, remove, starts, swap
from .studio_words import add_line, set_line
from .workout import action_box

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "output"
MINE = " - my edit"
W, H = 1080, 1920
PREVIEW_W, PREVIEW_H = 540, 960
MAX_UNDO = 100
SWAP_TRIES = 4           # shots looked at per swap before giving up on finding one without smoking
CUT_DRIFT = 3            # frames a cut in the finished video may sit from where it was planned
PIECES_AT_ONCE = 2
SMALL = (24, 42)         # picture size used to find the cuts

_lock = threading.RLock()  # one change at a time: two quick clicks must not both start from the same version


# ---------- files ----------

def teaser_folder(path: str) -> Path:
    """The teaser's work folder, only if it's a real one inside output/."""
    p, out = Path(path).resolve(), OUTPUT.resolve()
    if not path or out not in p.parents or not all((p / f).is_file() for f in ("edit.json", "props.json", "cut_raw.mp4")):
        raise EditError("That teaser can't be opened here.")
    return p


def home(work: Path) -> Path:
    """Where this teaser's edits live."""
    return work.parent.with_name(work.parent.name + MINE) / work.name


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")  # written whole, then swapped in: a crash can't leave half a file
    tmp.write_text(json.dumps(data, indent=1))
    tmp.replace(path)


def _read(path: Path):
    return json.loads(path.read_text())


def teasers() -> list[dict]:
    """Teasers that can be opened, newest first."""
    found = []
    for f in OUTPUT.glob("*/*/*/edit.json"):
        work = f.parent
        if work.parent.name.endswith(MINE) or not all((work / n).is_file() for n in ("props.json", "cut_raw.mp4")):
            continue
        if "hook" in _read(f):
            found.append({"work": str(work), "name": work.parent.name, "at": f.stat().st_mtime,
                          "edited": (home(work) / "project.json").exists()})
    return sorted(found, key=lambda t: -t["at"])


# ---------- project ----------

def raw_starts(video: Path, planned: list[int]) -> list[int]:
    """Where each shot really starts in the finished cut, then its end. Joining the shots loses a frame now and
    then, so the planned place can be a little off, and one wrong frame shows as a flash of the next shot."""
    w, h = SMALL
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-an", "-vf", f"scale={w}:{h},format=gray",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.int16)
    jump = np.abs(np.diff(f, axis=0)).mean(axis=(1, 2))  # jump[k]: how different frame k+1 is from frame k
    out, drift = [0], 0
    for p in planned[1:-1]:
        near = [k for k in range(p + drift - CUT_DRIFT, p + drift + CUT_DRIFT + 1) if out[-1] < k < len(f)]
        at = max(near, key=lambda k: jump[k - 1]) if near else min(p + drift, len(f) - 1)
        drift = at - p
        out.append(at)
    return [*out, len(f)]


def _fingerprint(work: Path) -> str:
    e = _read(work / "edit.json")
    return hashlib.sha1(json.dumps([e["kept"], e["hook"]]).encode()).hexdigest()[:12]


def _template(name: str) -> dict:
    return next((t for t in map(_read, sorted((ROOT / "templates").glob("*.json"))) if t.get("name") == name), {})


def _first_version(work: Path) -> list[dict]:
    e, props = _read(work / "edit.json"), _read(work / "props.json")
    planned = [0, *[round(c * FPS) for c in props["cuts"]], props["durationInFrames"]]
    if len(planned) != len(e["kept"]) + 1:
        raise EditError("This teaser's shot list doesn't match its video. Make the teaser again first.")
    real = raw_starts(work / "cut_raw.mp4", planned)
    zooms = _template(e["template"]).get("zoom", {}).get("cycle") or [1.0]
    return [{"clip": k["clip"], "cs": float(k["t"].split("-")[0]), "n": b - a, "zoom": zooms[i % len(zooms)],
             "colour": k.get("colour"), "raw": {"a": real[i], "n": max(1, real[i + 1] - real[i])}}
            for i, (k, a, b) in enumerate(zip(e["kept"], planned, planned[1:]))]


def _first_words(props: dict) -> dict:
    return {"words": props["words"], "lines": props.get("lines") or lyric_lines(props["words"])}


def _with_words(work: Path, p: dict) -> dict:
    """An edit saved before words could be edited: same shots and undo steps, now with the teaser's own words."""
    text = _first_words(_read(work / "props.json"))
    return {**p, "text": text, "history": [h if isinstance(h, dict) else {"shots": h, "text": text} for h in p["history"]]}


def open_project(work: Path) -> dict:
    """The saved edits, or a fresh start from the finished teaser. A teaser that was made again starts over
    (the shots are different ones); the old edits stay on disk."""
    f, made = home(work) / "project.json", _fingerprint(work)
    with _lock:
        if f.exists():
            p = _read(f)
            if p["made"] == made:
                return p if "text" in p else _with_words(work, p)
            f.rename(f.with_name(f"project.old-{time.strftime('%Y%m%d-%H%M%S')}.json"))
        props = _read(work / "props.json")
        p = {"made": made, "shots": _first_version(work), "history": [], "turned_down": [],
             "text": _first_words(props)}
        _write(f, p)
        return p


# ---------- clips ----------

def _drive() -> dict[str, Path]:
    return library._paths()


def clip_path(work: Path, name: str) -> Path:
    known = next((Path(v) for v in _read(work / "edit.json")["videos"] if Path(v).name == name), None)
    path = known if known and known.is_file() else _drive().get(name)
    if not path or not path.is_file():
        raise EditError("I can't find this clip. Plug in the drive it's on and try again.")
    return path


def _shared(work: Path, name: str) -> Path:
    return work.parent.parent / Path(name).stem


def _remembered(path: Path, make):
    """A measurement kept on disk, so only the first use of a clip is slow."""
    if path.exists():
        return _read(path)
    value = make()
    _write(path, value)
    return value


def clip_length(work: Path, name: str) -> float:
    return _remembered(_shared(work, name) / "studio_info.json", lambda: edit.probe(clip_path(work, name)))["dur"]


def _swap_clips(work: Path) -> list[dict]:
    """The teaser's clips that are plugged in, with what's already known about their moments."""
    out = []
    for v in _read(work / "edit.json")["videos"]:
        name = Path(v).name
        shared, looks = _shared(work, name), sorted(_shared(work, name).glob("teaser_look_v2-*.json"))
        if not looks or not (shared / "motion.json").exists():
            continue
        try:
            clip_path(work, name)
        except EditError:
            continue
        checks = {k: c for f in sorted(shared.glob("teaser_checks_v*.json")) for k, c in _read(f).items()}
        never = [{"span": s, "ok": False} for s in library.never_spans(name)]
        spans = [((float(k.split("-")[0]), sum(map(float, k.split("-")))), c["ok"]) for k, c in checks.items()]
        look = _read(looks[-1])
        out.append({"name": name, "dur": clip_length(work, name), "motion": _read(shared / "motion.json"), "look": look,
                    "_look_t": [f["t"] for f in look], "checks": [*never, *({"span": s, "ok": ok} for s, ok in spans)]})
    if not out:
        raise EditError("I can't reach this teaser's clips. Plug in the drive it's on and try again.")
    return out


def shot_colours(project_work: Path, shots: list[dict]) -> list[dict]:
    """New shots get their lyric colour from their own picture."""
    out = []
    for s in shots:
        if s["colour"] is None:
            cache = _shared(project_work, s["clip"]) / "teaser_colours.json"
            found = teaser_color.shot_colour(clip_path(project_work, s["clip"]), s["cs"] + s["n"] / FPS / 2, cache)
            s = {**s, "colour": found["hex"]}
        out.append(s)
    return out


# ---------- the buttons ----------

def _smoking(work: Path, shot: dict) -> bool | None:
    """Whether the shot shows smoking; None when the model couldn't look."""
    clip = {"name": shot["clip"], "video": clip_path(work, shot["clip"]), "shared": _shared(work, shot["clip"])}
    look = teaser_shots.check_shot(clip, shot["cs"], shot["n"] / FPS)
    return None if look.get("unchecked") else look["seen"].get("smoking") is not False


def _swapped(work: Path, p: dict, i: int) -> tuple[list[dict], list[dict], bool]:
    """(new shots, every moment turned down so far, whether the new one could be checked for smoking)."""
    shots, clips = p["shots"], _swap_clips(work)
    turned = [*p["turned_down"], {k: shots[i][k] for k in ("clip", "cs", "n")}]
    for _ in range(SWAP_TRIES):
        new = swap(shots, i, clips, turned)
        _note(work, "swap", i, next((c["about"] for c in library.catalog() if c["file"] == new[i]["clip"]), ""))
        smoking = _smoking(work, new[i])
        if not smoking:
            return new, turned, smoking is not None
        turned = [*turned, {k: new[i][k] for k in ("clip", "cs", "n")}]
    raise EditError("I only found shots that might show smoking, so I left this one as it was.")


def _change_shots(work: Path, p: dict, action: str, i) -> dict:
    shots, turned, checked = p["shots"], p["turned_down"], True
    if not isinstance(i, int) or not 0 <= i < len(shots):
        raise EditError("Pick a shot first.")
    if action == "swap":
        new, turned, checked = _swapped(work, p, i)
    else:
        if action == "longer":
            beat = FPS * 60 / _read(work / "edit.json")["bpm"]
            new = longer(shots, i, beat, clip_length(work, shots[i]["clip"]))
        else:
            new = remove(shots, i, lambda name: clip_length(work, name))
        for s in (s for s in new if s["raw"] is None and s not in shots):  # a longer shot shows new footage
            span = (s["cs"], s["cs"] + s["n"] / FPS)
            smoking = any(a < span[1] and b > span[0] for a, b in library.never_spans(s["clip"])) or _smoking(work, s)
            if smoking:
                raise EditError("That would bring in a part you don't want shown. Try Swap instead.")
            checked = checked and smoking is not None
    new = shot_colours(work, new)
    for s in new:
        if s["raw"] is None:
            _piece(work, s, PREVIEW_W, PREVIEW_H)  # made before saving: a shot that can't be made isn't kept
    return {**p, "shots": new, "turned_down": turned, "unchecked": not checked}


def _change_transition(p: dict, i, name: str) -> dict:
    """The cut into shot i gets this transition; no name takes it away."""
    shots = p["shots"]
    if not isinstance(i, int) or not 0 <= i < len(shots):
        raise EditError("Pick a shot first.")
    if i == 0:
        raise EditError("The first shot has nothing before it. Pick the shot you want to move into.")
    if name and name not in studio_transitions.NAMES:
        raise EditError("I don't know that transition.")
    return {**p, "shots": [{**s, "into": name} if k == i else s for k, s in enumerate(shots)], "unchecked": False}


def _change_look(p: dict, name: str) -> dict:
    if name and name not in studio_looks.LOOKS:
        raise EditError("I don't know that look.")
    return {**p, "look": name, "unchecked": False}


def _change_words(p: dict, action: str, line, text, at) -> dict:
    words, lines, total = p["text"]["words"], p["text"]["lines"], starts(p["shots"])[-1] / FPS
    new = set_line(words, lines, line, text, total) if action == "line" else add_line(words, lines, text, at, total)
    return {**p, "text": {"words": new[0], "lines": new[1]}, "unchecked": False}


# ---------- live: what's happening right now, for every open editor ----------

def _note(work: Path, action: str, shot: int | None = None, trying: str = "") -> None:
    _write(home(work) / "now.json", {"action": action, "shot": shot, "trying": trying, "pid": os.getpid()})


@contextmanager
def _working(work: Path, action: str, shot: int | None = None):
    _note(work, action, shot)
    try:
        yield
    finally:
        (home(work) / "now.json").unlink(missing_ok=True)


def _doing(f: Path) -> dict | None:
    """The work a now.json tells of; None when there's none, or the program doing it has stopped."""
    try:
        now = _read(f)
        os.kill(now["pid"], 0)  # signal 0 only asks whether it's still running
        return {k: now[k] for k in ("action", "shot", "trying")}
    except (OSError, ValueError, KeyError):
        return None


def _rev(p: dict) -> str:
    return f"{_version(p)}-{len(p['history'])}"


def live(work: Path) -> dict:
    """Asked every second or so by the screen, so it never waits for a change that's being made."""
    f = home(work) / "project.json"
    busy = [x.parent for x in OUTPUT.glob(f"*/*{MINE}/*/now.json") if x.parent != home(work) and _doing(x)]
    others = [t for t in teasers() if home(Path(t["work"])) in busy] if busy else []
    return {"ok": True, "rev": _rev(_read(f)) if f.exists() else "", "doing": _doing(home(work) / "now.json"),
            "elsewhere": {k: others[0][k] for k in ("work", "name")} if others else None}


def change(work: Path, action: str, i: int | None = None, text: str = "", at: float | None = None) -> dict:
    """One press of a button. Returns the project as it is now; raises EditError when it can't be done.
    i: the shot, or for "line" the subtitle line. text: the words, or the transition's or look's id."""
    with _lock, _working(work, action, i if action in ("swap", "longer", "remove", "transition") else None):
        p = open_project(work)
        if action == "undo":
            if not p["history"]:
                raise EditError("There's nothing to undo.")
            new = {**p, **p["history"][-1], "history": p["history"][:-1], "unchecked": False}
        elif action in ("swap", "longer", "remove", "line", "add", "transition", "look"):
            new = (_change_shots(work, p, action, i) if action in ("swap", "longer", "remove") else _change_transition(p, i, text)
                   if action == "transition" else _change_look(p, text) if action == "look" else _change_words(p, action, i, text, at))
            before = {"shots": p["shots"], "text": p["text"], "look": p.get("look", "")}
            new = {**new, "history": [*p["history"], before][-MAX_UNDO:]}
        else:
            raise EditError("I don't know that button.")
        _write(home(work) / "project.json", new)
        return new


# ---------- picture ----------

def _crop(work: Path, shot: dict) -> str:
    """The same framing the teaser maker uses (edit.render): around the face, leaning in on the movement."""
    video, t0, t1 = clip_path(work, shot["clip"]), shot["cs"], shot["cs"] + shot["n"] / FPS
    g = _remembered(_shared(work, shot["clip"]) / "studio_frame.json", lambda: edit._geometry(video, W, H))
    f, cx = action_box(video, t0, t1), g["cx"]
    if g["w"] > g["cw"] + 8:  # wider than the video: follow the face
        cx = int(min(max(edit.face_x_at(video, t0, t1, g["fx"]) * g["w"] - g["cw"] / 2, 0), g["w"] - g["cw"]))
    z = max(shot["zoom"], f["z"])
    zw, zh = int(g["cw"] / z) // 2 * 2, int(g["ch"] / z) // 2 * 2
    x = int(min(max(f["x"] * g["w"] - zw / 2, cx), cx + g["cw"] - zw))
    y = int(min(max(f["y"] * g["h"] - zh / 2, g["cy"]), g["cy"] + g["ch"] - zh))
    return f"crop={zw}:{zh}:{x}:{y}"


def _piece(work: Path, shot: dict, w: int, h: int, grade: str = "") -> Path:
    """One shot as its own silent video, exactly shot["n"] frames long, with its colours. Made once, then reused."""
    raw = shot["raw"]
    key = json.dumps([_fingerprint(work), raw, shot["n"]] if raw else [shot["clip"], shot["cs"], shot["n"], shot["zoom"]])
    key += grade
    out = home(work) / "pieces" / f"{hashlib.sha1(key.encode()).hexdigest()[:14]}-{w}.mp4"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    if raw:  # half a frame early, so rounding can't skip the shot's first frame
        source = ["-ss", f"{max(0.0, (raw['a'] - 0.5) / FPS):.4f}", "-i", str(work / "cut_raw.mp4")]
        look = f"trim=end_frame={raw['n']}"
    else:
        source = ["-hwaccel", "videotoolbox", "-ss", f"{shot['cs']:.3f}", "-i", str(clip_path(work, shot["clip"]))]
        look = f"fps={FPS},{_crop(work, shot)}"
    tmp = out.with_name(f"{out.stem}.{threading.get_ident()}.tmp.mp4")
    small = w < W
    subprocess.run(["ffmpeg", "-v", "error", "-y", *source, "-an", "-vf",
                    f"{look},scale={w}:{h},setsar=1,{grade + ',' if grade else ''}format=yuv420p,tpad=stop_mode=clone:stop_duration=1,setpts=N/({FPS}*TB)",
                    "-r", str(FPS), "-frames:v", str(shot["n"]), "-c:v", "libx264", "-preset", "veryfast" if small else "medium",
                    "-crf", "23" if small else "14", "-bf", "0", "-video_track_timescale", "15360", str(tmp)], check=True)
    tmp.replace(out)
    return out


def _thumb(piece: Path) -> Path:
    out = piece.with_suffix(".jpg")
    if not out.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(piece), "-vf", "thumbnail=12,scale=160:-2",
                        "-frames:v", "1", "-q:v", "4", str(out)], check=True)
    return out


def _with_transitions(shots: list[dict], pieces: list[Path], w: int, h: int) -> list[Path]:
    """The pieces with each chosen transition drawn over the cut it belongs to. Every piece keeps its length."""
    names = ["", *(s.get("into") or "" for s in shots[1:]), ""]

    def one(i: int) -> Path:
        before, after = names[i], names[i + 1]
        if not before and not after:
            return pieces[i]
        n, small = shots[i]["n"], w < W
        sides = [studio_transitions.side_frames(before, shots[i - 1]["n"], n) if before else 0,
                 studio_transitions.side_frames(after, n, shots[i + 1]["n"]) if after else 0]
        key = json.dumps([pieces[i].name, before, pieces[i - 1].name if before else "", after, pieces[i + 1].name if after else "", sides])
        out = pieces[i].with_name(f"{hashlib.sha1(key.encode()).hexdigest()[:14]}-{w}.mp4")
        if not out.exists():
            into = (before, studio_transitions.one_frame(pieces[i - 1], shots[i - 1]["n"] - 1, w, h), sides[0]) if before else None
            out_of = (after, studio_transitions.one_frame(pieces[i + 1], 0, w, h), sides[1]) if after else None
            studio_transitions.treat(pieces[i], n, (w, h), into, out_of, out, "23" if small else "14", "veryfast" if small else "medium")
        return out
    with ThreadPoolExecutor(PIECES_AT_ONCE) as pool:
        return list(pool.map(one, range(len(shots))))


def _join(work: Path, shots: list[dict], w: int, h: int, out: Path, look: str = "") -> list[Path]:
    """The shots in order with the song on top. The song track is the finished teaser's own, untouched.
    Gives back the shots' pieces without transitions, for the pictures in the timeline."""
    with ThreadPoolExecutor(PIECES_AT_ONCE) as pool:
        plain = list(pool.map(lambda s: _piece(work, s, PREVIEW_W, PREVIEW_H), shots)) if look else []
        grades = studio_looks.grades(look, plain) if look else [""] * len(shots)
        pieces = list(pool.map(lambda x: _piece(work, x[0], w, h, x[1]), zip(shots, grades)))
    if out.exists():
        return pieces
    names = out.with_suffix(".txt")
    names.write_text("".join(f"file 'pieces/{p.name}'\n" for p in _with_transitions(shots, pieces, w, h)))  # hashed names: nothing to escape
    tmp = out.with_name(out.stem + ".tmp.mp4")
    song = work / "song.wav" if (work / "song.wav").exists() else work / "cut.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(names), "-i", str(song),
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
                    "-t", f"{starts(shots)[-1] / FPS:.3f}", "-movflags", "+faststart", str(tmp)], check=True)
    tmp.replace(out)
    names.unlink()
    return pieces


def _words(p: dict) -> list[dict]:
    words, shots = p["text"]["words"], p["shots"]
    if not all(s["colour"] for s in shots):
        return words
    return teaser_color.colour_words(words, [f / FPS for f in starts(shots)], [s["colour"] for s in shots])


def _look_pictures(work: Path, shots: list[dict]) -> list[dict]:
    """Each look on the longest shot, so it can be picked by eye."""
    plain = _piece(work, max(shots, key=lambda s: s["n"]), PREVIEW_W, PREVIEW_H)
    source, out = _thumb(plain), [{"id": "", "name": studio_looks.AS_FILMED, "thumb": str(_thumb(plain))}]
    for k, (name, style) in studio_looks.LOOKS.items():
        f = source.with_name(f"{source.stem}-{k}-{hashlib.sha1(style.encode()).hexdigest()[:6]}.jpg")
        if not f.exists():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-vf", style or "null", "-frames:v", "1", "-q:v", "4", str(f)], check=True)
        out.append({"id": k, "name": name, "thumb": str(f)})
    return out


def view(work: Path) -> dict:
    """Everything the screen needs. Makes the preview if this version doesn't have one yet."""
    with _lock:
        p = open_project(work)
        shots, props = p["shots"], _read(work / "props.json")
        look = p.get("look", "")
        name = hashlib.sha1(json.dumps([p["made"], shots, *([look] if look else [])]).encode()).hexdigest()[:12]
        preview = home(work) / f"preview-{name}.mp4"
        pieces = _join(work, shots, PREVIEW_W, PREVIEW_H, preview, look)
        thumbs = [_thumb(x) for x in pieces]
        recent = sorted(home(work).glob("preview-*.mp4"), key=lambda f: f.stat().st_mtime)
        for old in [f for f in recent if f != preview][:-3]:  # a few stay for a quick undo
            old.unlink()
    about = {c["file"]: c["about"] for c in library.catalog()}
    at = starts(shots)
    return {"work": str(work), "name": work.parent.name, "preview": str(preview), "seconds": at[-1] / FPS,
            "shots": [{"start": at[i] / FPS, "seconds": s["n"] / FPS, "thumb": str(thumbs[i]), "clip": s["clip"],
                       "about": about.get(s["clip"], ""), "into": s.get("into") or "" if i else ""} for i, s in enumerate(shots)],
            "words": _words(p), "lines": p["text"]["lines"], "unchecked": bool(p.get("unchecked")), "style": {**DEFAULT_STYLE, **props["style"]}, "face": props.get("face"),
            "look": look, "looks": _look_pictures(work, shots), "transitions": studio_transitions.NAMES,
            "undo": len(p["history"]), "rev": _rev(p), "saved": _saved(work, _version(p))}


# ---------- save ----------

def _version(p: dict) -> str:
    return hashlib.sha1(json.dumps([p["made"], p["shots"], p["text"], *([p["look"]] if p.get("look") else [])]).encode()).hexdigest()[:12]


def _final(work: Path) -> Path:
    e = _read(work / "edit.json")
    return work.parent.parent / f"{work.parent.name}{MINE} - {e['template']}.mp4"


def _saved(work: Path, version: str) -> str:
    """The saved video, if it's this exact version."""
    f = home(work) / "saved.json"
    return str(_final(work)) if f.exists() and _read(f)["version"] == version and _final(work).exists() else ""


def save(work: Path) -> Path:
    """The full-quality video with lyrics, as a new file beside the original teaser."""
    with _working(work, "save"):
        return _save(work)


def _save(work: Path) -> Path:
    from . import motion
    p = open_project(work)
    shots, out, final = p["shots"], home(work), _final(work)
    version = _version(p)
    cut = out / "cut.mp4"
    cut.unlink(missing_ok=True)
    _join(work, shots, W, H, cut, p.get("look", ""))
    e, at = _read(work / "edit.json"), starts(shots)
    props = {**_read(work / "props.json"), "cuts": [round(f / FPS, 3) for f in at[1:-1]], "words": _words(p), "lines": p["text"]["lines"]}
    _write(out / "props.json", props)
    _write(out / "render.json", {**_read(work / "render.json"), "cut": str(cut), "out": str(final)})
    motion.render_props(out)
    kept = [{"clip": s["clip"], "t": f"{s['cs']:.2f}-{s['cs'] + s['n'] / FPS:.2f}", "colour": s["colour"], "transition": s.get("into") or "", "check": "picked in the editor"
             if s["raw"] is None else "kept from the teaser"} for s in shots]
    _write(out / "edit.json", {**e, "output": str(final), "kept": kept, "lyrics": " ".join(w["w"] for w in p["text"]["words"]), "edited_from": str(work), "look": p.get("look", ""),
                               "swapped_away": p["turned_down"]})
    _write(out / "saved.json", {"version": version, "at": round(time.time())})
    for f in (out / "pieces").glob(f"*-{W}.mp4"):  # big files, and quick to make again
        f.unlink()
    return final


# ---------- web ----------

def _media(path: str) -> str:
    from urllib.parse import quote
    return "/media?path=" + quote(path)


def for_screen(work: Path) -> dict:
    v = view(work)
    return {**v, "ok": True, "preview": _media(v["preview"]), "saved": _media(v["saved"]) if v["saved"] else "",
            "shots": [{**s, "thumb": _media(s["thumb"])} for s in v["shots"]], "looks": [{**s, "thumb": _media(s["thumb"])} for s in v["looks"]]}


def answer(route: str, data: dict) -> tuple[dict, int]:
    """(reply, status) for /api/studio/<route>. Problems the person can act on come back as plain words."""
    try:
        if route == "teasers":
            return {"ok": True, "teasers": teasers()}, 200
        work = teaser_folder(str(data.get("work") or ""))
        if route == "live":
            return live(work), 200
        if route == "open":
            return for_screen(work), 200
        if route == "change":
            change(work, str(data.get("action")), data.get("shot"), data.get("text") or "", data.get("at"))
            return for_screen(work), 200
    except EditError as e:
        return {"ok": False, "error": str(e)}, 400
    except (OSError, subprocess.CalledProcessError, KeyError, ValueError) as e:
        print(f"studio {route}: {type(e).__name__}: {e}", flush=True)  # the details, for output/_dashboard.log
        return {"ok": False, "error": "That didn't work. Your edit is safe; try again."}, 500
    return {"ok": False, "error": "Not found."}, 404


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == "save":
        print(save(teaser_folder(sys.argv[2])))
    else:
        sys.exit("usage: python -m tbncut.studio save <teaser folder>")
