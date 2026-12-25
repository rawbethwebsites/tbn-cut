"""Every finished video, for the My videos page: read from output/ itself, so nothing goes missing when the job list moves on."""
import hashlib
import json
import re
import subprocess
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "output"
COVERS = "_covers"
COVER_W = 540
MINE = " - my edit"
CAMERA_NAME = re.compile(r"^DJI_\d{14}_(\d{4})_D$")
_making = threading.Lock()


def label(stem: str, folder: str) -> tuple[str, bool]:
    """(a name people can read, whether it's the user's own edit) from "<name> - <style>"."""
    name = stem.rsplit(" - ", 1)[0]
    mine = name.endswith(MINE)
    name = name.removesuffix(MINE)
    if name.startswith(folder + " - "):
        name = name[len(folder) + 3:]
    if m := re.fullmatch(r"(.*?)\s*(?:teaser )?(\d+)s", name):
        return f"{(m[1] + ' ' if m[1] else '').capitalize()}{m[2]} second teaser", mine
    if m := CAMERA_NAME.match(name):
        return f"Clip {m[1]}", mine
    return {"mix": "All clips in one"}.get(name, name), mine


def _seconds(video: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                         capture_output=True, text=True, check=True).stdout
    return round(float(out), 1)


def _cover(video: Path) -> tuple[Path, float]:
    """A picture from the video and its length, made once for each version of the file."""
    at = video.stat()
    base = OUTPUT / COVERS / hashlib.sha1(f"{video}{at.st_mtime_ns}{at.st_size}".encode()).hexdigest()[:16]
    pic, note = base.with_suffix(".jpg"), base.with_suffix(".json")
    with _making:
        if not (pic.exists() and note.exists()):
            pic.parent.mkdir(parents=True, exist_ok=True)
            seconds = _seconds(video)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{seconds * 0.55:.2f}", "-i", str(video), "-vf", f"thumbnail=45,scale={COVER_W}:-2",
                            "-frames:v", "1", "-q:v", "4", str(pic)], check=True)
            note.write_text(json.dumps({"seconds": seconds}))
    return pic, json.loads(note.read_text())["seconds"]


def _work(video: Path) -> Path | None:
    """The folder this video was made in, for fixing its words."""
    home = video.parent / video.stem.rsplit(" - ", 1)[0]
    found = sorted((f.parent for f in home.glob("*/render.json") if (f.parent / "props.json").exists()), key=lambda d: d.stat().st_mtime)
    return found[-1] if found else None


def finished(busy: set[str] = frozenset()) -> list[dict]:
    """Newest first. busy: teaser names being saved now; their half-written video is left out."""
    found = []
    for f in OUTPUT.glob("*/*.mp4"):
        if f.name.endswith((".master.mp4", ".tmp.mp4", "].mp4")) or " - " not in f.stem or f.parent.name.startswith("_"):
            continue
        base = f.stem.rsplit(" - ", 1)[0].removesuffix(MINE)
        name, mine = label(f.stem, f.parent.name)
        if mine and base in busy:
            continue
        try:
            pic, seconds = _cover(f)
        except (subprocess.CalledProcessError, ValueError, OSError):
            continue  # still being written, or broken: it shows up once it can be read
        teaser = f.parent / base / "music-teaser"
        work = _work(f)
        found.append({"file": str(f), "name": name, "mine": mine, "group": f.parent.name, "key": f"{f.parent.name}/{base}", "at": f.stat().st_mtime,
                      "size": f.stat().st_size, "seconds": seconds, "cover": str(pic),
                      "studio": str(teaser) if (teaser / "cut_raw.mp4").exists() and (teaser / "edit.json").exists() else "",
                      "work": str(work) if work and not mine else ""})
    return sorted(found, key=lambda v: -v["at"])
