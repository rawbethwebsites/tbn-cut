"""Sound for each edit: a different audited bank sound per graphic, Openverse beds, and a check of every finished video.

Each graphic beat gets its own sound from earshot's full bank (252 sounds, pure DSP, no licence). Picks follow from
the beats, so the same edit always gets the same sounds. Every take is audited; a take that fails is skipped.
If earshot isn't installed the beats keep the fixed pack in motion/public/sfx/.

    python -m tbncut.soundbank pools                 # how many bank sounds each graphic type chooses from
    python -m tbncut.soundbank bed "calm piano" DIR  # download an Openverse bed + CREDITS.md into DIR
    python -m tbncut.soundbank report <video>        # the sound check every render gets

style.music = "openverse:<search words>" in a template gives an edit an Openverse bed.
"""
import argparse
import hashlib
import json
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .sfx import ENV, TAKES, earshot_py

OPENVERSE = Path.home() / "TBN-HQ" / "bin" / "tbn-openverse"
BEDS = Path.home() / ".ai-video-editor" / "openverse-beds"
# Graphic type -> the bank kind it draws from, and the peak (dBFS) that sits level with the fixed pack.
BEAT_KINDS = {"hook": ("hit", -4.0), "keyword": ("pop", -7.0), "list": ("pop", -7.0), "stat": ("bell", -9.0),
              "quote": ("bell", -9.0), "versus": ("whoosh.short", -7.0), "cutaway": ("whoosh.short", -7.0),
              "broll": ("whoosh.short", -7.0), "screen": ("whoosh.short", -7.0)}
# Too gimmicky for spoken edits, or built for typing and not for a graphic landing.
SKIP = {"glitch", "pro_glitch", "drip", "typing_key", "pro_typing_key", "pro_typing_run"}
MAX_DUR = 1.5
TARGET_LUFS, LUFS_MARGIN, MAX_TRUE_PEAK, MAX_SILENCE = -14.0, 1.5, -1.0, 0.25


def _earshot(*args: str) -> dict:
    """One earshot call with JSON back; torch can print a warning line before the JSON."""
    p = subprocess.run([str(earshot_py()), "-m", "earshot", *args, "--json"], capture_output=True, text=True, env=ENV)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout).strip().splitlines()[-1])
    return json.loads(p.stdout[p.stdout.index("{"):])


def pools(sounds: list[dict]) -> dict[str, list[str]]:
    """Bank kind -> sound ids a graphic may use, sorted so a pick never depends on the bank's order."""
    kinds = {kind for kind, _ in BEAT_KINDS.values()}
    out: dict[str, list[str]] = {k: [] for k in kinds}
    for s in sounds:
        if s["category"] in SKIP or s["dur_s"] > MAX_DUR:
            continue
        for kind in kinds & set(s["kinds"]):
            out[kind].append(s["id"])
    return {k: sorted(v) for k, v in out.items()}


def plan(beats: list[dict], pool: dict[str, list[str]]) -> dict[int, list[str]]:
    """Beat index -> sounds to try, best first. The same beats give the same list, and no sound repeats until its
    kind has run out."""
    seed = hashlib.sha256(json.dumps([[b.get("type"), b.get("text")] for b in beats]).encode()).hexdigest()
    rng = random.Random(seed)
    order = {k: rng.sample(pool[k], len(pool[k])) for k in sorted(pool)}  # sorted: the shuffle must not follow dict order
    seen = {k: 0 for k in pool}
    out: dict[int, list[str]] = {}
    for i, b in enumerate(beats):
        spec = BEAT_KINDS.get(b.get("type"))
        if not spec or not order.get(spec[0]):
            continue
        kind, ids = spec[0], order[spec[0]]
        at = seen[kind] % len(ids)
        seen[kind] += 1
        out[i] = ids[at:] + ids[:at]
    return out


def _take(sound: str, peak: float) -> Path | None:
    """A rendered, audited take, 16-bit 48k stereo like the fixed pack. None if it fails the audit."""
    dest = TAKES / "bank" / f"{sound.replace('/', '_').replace('.', '-')}{peak:+.0f}.wav"
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    raw = dest.with_suffix(".raw.wav")
    got = _earshot("sfx", "render", sound, "-o", str(raw), "--peak", str(peak))
    if not got["meta"]["checks"]["ok"]:
        raw.unlink(missing_ok=True)
        return None
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-ac", "2", "-c:a", "pcm_s16le", str(dest)], check=True)
    raw.unlink(missing_ok=True)
    return dest


def assign(beats: list[dict], work: Path) -> list[dict]:
    """Give each graphic beat its own bank sound: b["sfx"] is a file in work/ (render_props sends it to Remotion)."""
    try:
        pool = pools(_earshot("sfx", "list")["sounds"])
    except (RuntimeError, SystemExit, ValueError) as e:
        print(f"sound: bank not available, using the fixed pack ({e})")
        return beats
    used = []
    for i, tries in plan(beats, pool).items():
        peak = BEAT_KINDS[beats[i]["type"]][1]
        for sound in [x for x in tries if x not in used][:5]:
            take = _take(sound, peak)
            if take:
                name = f"sfx-{i:02d}.wav"
                shutil.copyfile(take, work / name)
                beats[i]["sfx"] = name
                used.append(sound)
                break
    (work / "sounds.json").write_text(json.dumps(used, indent=2))
    print(f"sound: {len(set(used))} different bank sound(s) on {len(used)} graphic(s)")
    return beats


def bed(query: str, folder: Path) -> tuple[Path, Path] | None:
    """Openverse music or ambience for commercial use and editing, kept per search: (track, CREDITS.md).
    None if Openverse can't give us one; the edit then goes out without a bed."""
    d = folder / re.sub(r"[^a-z0-9]+", "-", query.lower()).strip("-")
    credits = d / "CREDITS.md"
    if not credits.exists():
        if not OPENVERSE.exists():  # optional helper, not part of the install
            print(f"sound: no Openverse helper at {OPENVERSE}, no bed")
            return None
        p = subprocess.run([str(OPENVERSE), "get", query, "--audio", "--n", "4", "--out", str(d)], capture_output=True, text=True)
        if p.returncode != 0:
            print(f"sound: Openverse gave no bed for '{query}': {(p.stderr or p.stdout).strip().splitlines()[0][:120]}")
            return None
    tracks = sorted(x for x in d.iterdir() if x.suffix.lower() in {".mp3", ".ogg", ".wav", ".flac", ".m4a"}) if d.exists() else []
    if not tracks:
        print(f"sound: Openverse gave no bed for '{query}'")
        return None
    if len(tracks) > 1:
        try:
            best = _earshot("rank", query, *map(str, tracks))
            tracks = [Path(best["ranked"][0]["file"])]
        except (RuntimeError, SystemExit, ValueError, KeyError, IndexError):
            pass  # first track is still a licensed match for the search
    return tracks[0], credits


def problems(m: dict) -> list[str]:
    """What's wrong with a finished video's sound, from earshot's meters. Empty = pass."""
    out = []
    if abs(m["lufs"] - TARGET_LUFS) > LUFS_MARGIN:
        out.append(f"loudness {m['lufs']} LUFS, want {TARGET_LUFS}")
    if m["true_peak_dbtp"] > MAX_TRUE_PEAK:
        out.append(f"true peak {m['true_peak_dbtp']} dBTP, want {MAX_TRUE_PEAK} or lower")
    if m["clipped_samples"]:
        out.append(f"{m['clipped_samples']} clipped samples")
    if m["digital_silence_frac"] > MAX_SILENCE:
        out.append(f"{m['digital_silence_frac']:.0%} of the video is silent")
    return out


def report(video: Path) -> dict:
    """The check every render gets: earshot's meters decide pass or fail, its listen-back goes in the report.
    Written beside the video as "<name>.sound.json". A failed check flags the video, it never deletes it."""
    video = Path(video)
    try:
        m = _earshot("measure", str(video))
        out = {"status": "pass", "problems": problems(m), "lufs": m["lufs"], "true_peak_dbtp": m["true_peak_dbtp"]}
        if out["problems"]:
            out["status"] = "fail"
        heard = _earshot("timeline", str(video), "--video", str(video), "--detail", "low")
        out["heard"] = heard.get("summary", "")
    except (RuntimeError, SystemExit, ValueError, KeyError) as e:
        out = {"status": "not checked", "problems": [str(e)]}
    video.with_suffix(".sound.json").write_text(json.dumps(out, indent=2))
    print(f"sound check {out['status'].upper()}: {video.name}" + "".join(f"\n  - {p}" for p in out["problems"]))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tbncut.soundbank", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("pools", help="bank sounds per kind")
    b = sub.add_parser("bed", help="download an Openverse bed")
    b.add_argument("query")
    b.add_argument("folder", type=Path, nargs="?", default=BEDS)
    r = sub.add_parser("report", help="check a finished video's sound")
    r.add_argument("video", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "pools":
        for kind, ids in sorted(pools(_earshot("sfx", "list")["sounds"]).items()):
            print(f"{kind:14s} {len(ids)}")
    elif a.cmd == "bed":
        got = bed(a.query, a.folder)
        if not got:
            return 1
        print(f"{got[0]}\n{got[1]}")
    else:
        return 1 if report(a.video)["status"] == "fail" else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
