"""The Library screen: every clip in the Video Catalog and every finished edit, playable, searchable and rated.

Clips stay where they are (on this Mac or any drive); this only reads them.
Ratings go to output/_ratings.json: they are the artist's own verdicts, kept to teach the shot picker.
"""
import csv
import json
import mimetypes
import os
import re
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "output"
CATALOG = ROOT / "Video Catalog"
NEVER_USE = CATALOG / "Never use.json"  # {file: {"why", "spans": [[from, to], ...]}}; no spans = the whole clip
FAMILY = "06 "           # catalog folder: private clips, never put in a video
RATINGS = OUTPUT / "_ratings.json"
# First match wins, so put the main drive first. Add your own clip folders here, e.g. Path("/Volumes/MyDrive/Clips").
SOURCES: list[Path] = []
RESCAN_SECONDS = 30      # clips move when they're sorted into folders
CHUNK = 1 << 20
MAX_RANGE = 8 * CHUNK    # a browser asks for "the rest of the file": answer in parts, never gigabytes at once
VERDICTS = ("love", "hate", "")

_lock = threading.Lock()
_index = {"at": 0.0, "paths": {}}


def clip_paths(sources: list[Path] | None = None) -> dict[str, Path]:
    """File name -> where that clip is now."""
    found: dict[str, Path] = {}
    for root in SOURCES if sources is None else sources:
        for folder, _, names in os.walk(root):
            for n in names:
                if n.upper().endswith(".MP4") and not n.startswith("."):
                    found.setdefault(n, Path(folder) / n)
    return found


def _paths() -> dict[str, Path]:
    with _lock:
        if time.time() - _index["at"] > RESCAN_SECONDS:
            _index.update(at=time.time(), paths=clip_paths())
        return _index["paths"]


def catalog(folder: Path = CATALOG) -> list[dict]:
    f = folder / "Video Catalog.csv"
    if not f.exists():
        return []
    with open(f, newline="", encoding="utf-8-sig") as fh:
        return [{"file": r["File"], "folder": r["Folder"], "date": r["Date"], "length": r["Length"],
                 "shape": r["Shape"], "about": r["Description"]} for r in csv.DictReader(fh)]


def never_spans(file: str) -> list[tuple[float, float]]:
    """The parts of a clip (seconds) that may never be used in a video."""
    whole = [(0.0, float("inf"))]
    if any(c["file"] == file and c["folder"].startswith(FAMILY) for c in catalog()):
        return whole
    rule = json.loads(NEVER_USE.read_text()).get(file) if NEVER_USE.exists() else None
    return [] if rule is None else [(float(a), float(b)) for a, b in rule.get("spans", [])] or whole


def edits(output: Path = OUTPUT) -> list[dict]:
    """Finished edits, newest first."""
    vids = [p for p in output.glob("*/*.mp4") if not p.parent.name.startswith("_") and not p.name.startswith(".")]
    return [{"file": str(p.relative_to(output)), "folder": "My edits", "date": time.strftime("%Y-%m-%d", time.localtime(p.stat().st_mtime)),
             "length": "", "shape": "Vertical", "about": p.stem, "edit": True}
            for p in sorted(vids, key=lambda p: -p.stat().st_mtime)]


def ratings(path: Path = RATINGS) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


def rate(file: str, verdict: str, note: str, path: Path = RATINGS) -> dict:
    """Save one verdict; an empty verdict and note removes it."""
    if verdict not in VERDICTS:
        raise ValueError("Pick love or hate.")
    with _lock:
        kept = {k: v for k, v in ratings(path).items() if k != file}
        if verdict or note.strip():
            kept = {**kept, file: {"verdict": verdict, "note": note.strip()[:500], "at": round(time.time())}}
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")  # written whole, then swapped in: a crash can't leave half a file
        tmp.write_text(json.dumps(kept, indent=2))
        tmp.replace(path)
    return kept


def listing() -> dict:
    paths, marks = _paths(), ratings()
    thumbs = {p.stem for p in (CATALOG / "thumbs").glob("*.jpg")}
    clips = [{**c, "ready": c["file"] in paths, "thumb": Path(c["file"]).stem in thumbs} for c in catalog()]
    items = [{**e, "ready": True, "thumb": False} for e in edits()] + clips
    return {"items": [{**i, **{k: marks.get(i["file"], {}).get(k, "") for k in ("verdict", "note")}} for i in items]}


def find(file: str) -> Path | None:
    """A video by the name the listing gave it. Only catalogued clips and finished edits can be opened."""
    if file in {c["file"] for c in catalog()}:
        return _paths().get(file)
    if file in {e["file"] for e in edits()}:
        return OUTPUT / file
    return None


def byte_range(header: str | None, size: int) -> tuple[int, int] | None:
    """(first, last) byte to send, or None when the request can't be met."""
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", header or "bytes=0-")
    if not m or m.group(1) == m.group(2) == "" or size == 0:
        return None
    if m.group(1) == "":  # the last N bytes
        start, end = max(0, size - int(m.group(2))), size - 1
    else:
        start, end = int(m.group(1)), min(int(m.group(2) or size - 1), size - 1)
    if start > end:
        return None
    return start, min(end, start + MAX_RANGE - 1)


def send_video(handler, file: str) -> None:
    path = find(file)
    if not path or not path.is_file():
        return handler._send(404, b"This clip isn't on a connected drive.", "text/plain")
    size = path.stat().st_size
    span = byte_range(handler.headers.get("Range"), size)
    if span is None:
        return handler._send(416, b"", "text/plain", {"Content-Range": f"bytes */{size}"})
    start, end = span
    handler.send_response(206)
    handler.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "video/mp4")
    handler.send_header("Accept-Ranges", "bytes")
    handler.send_header("Content-Range", f"bytes {start}-{end}/{size}")
    handler.send_header("Content-Length", str(end - start + 1))
    handler.end_headers()
    left = end - start + 1
    try:
        with open(path, "rb") as fh:
            fh.seek(start)
            while left > 0 and (data := fh.read(min(CHUNK, left))):
                handler.wfile.write(data)
                left -= len(data)
    except (BrokenPipeError, ConnectionResetError):
        pass  # the viewer skipped to another moment or closed the clip


def send_thumb(handler, name: str) -> None:
    f = CATALOG / "thumbs" / Path(name).name
    if f.suffix != ".jpg" or not f.is_file():
        return handler._send(404, b"", "text/plain")
    handler._send(200, f.read_bytes(), "image/jpeg", {"Cache-Control": "max-age=3600"})
