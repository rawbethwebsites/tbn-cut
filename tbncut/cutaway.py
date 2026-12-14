"""Swap the picture of chosen moments for a coded animation, keeping the voice  (smoking shots).

    python -m tbncut.cutaway <work folder> 0-4:jobs 21.9-28.43:checklist

Times are in the cut. The animations go into cut.mp4 (the untouched cut is kept as cut.orig.mp4), then the
captions and graphics are rendered back on top. Run again with other spans and it starts from cut.orig.mp4.
"""
import json
import subprocess
import sys
from pathlib import Path

from .motion import BROWSER, MOTION, render_props


# Seconds into each animation: when its cards land and its ticks pop (motion/src/Cutaway.tsx).
SOUNDS = {
    "jobs": [(0.0, "whoosh"), (0.55, "pop"), (0.95, "pop"), (1.35, "pop"), (2.6, "chime")],
    "checklist": [(0.0, "whoosh"), (1.2, "pop"), (3.7, "whoosh"), (4.5, "tick"), (5.05, "tick"), (5.6, "chime")],
}


def render_clip(variant: str, seconds: float, fps: int, out: Path) -> Path:
    props = out.with_suffix(".json")
    props.write_text(json.dumps({"variant": variant, "seconds": seconds, "fps": fps}))
    subprocess.run(["npx", "remotion", "render", "Cutaway", str(out), f"--props={props}", "--codec=h264", "--crf=18",
                    "--muted", "--log=error", *([f"--browser-executable={BROWSER}"] if BROWSER.exists() else [])],
                   cwd=MOTION, check=True)
    return out


def splice(orig: Path, spans: list[tuple[float, float, Path]], out: Path, fps: int) -> None:
    """orig's picture with each span replaced; orig's audio is copied across untouched."""
    inputs, chains, labels, t, n = ["-i", str(orig)], [], [], 0.0, 0
    fmt = f"fps={fps},scale=1080:1920,setsar=1,format=yuv420p,setpts=PTS-STARTPTS"
    for k, (s, e, clip) in enumerate(sorted(spans, key=lambda x: x[0])):
        if s > t:
            chains.append(f"[0:v]trim={t}:{s},{fmt}[v{n}]")
            labels.append(f"[v{n}]")
            n += 1
        inputs += ["-i", str(clip)]
        chains.append(f"[{k + 1}:v]{fmt}[v{n}]")
        labels.append(f"[v{n}]")
        n += 1
        t = e
    chains.append(f"[0:v]trim=start={t},{fmt}[v{n}]")
    labels.append(f"[v{n}]")
    graph = ";".join(chains) + f";{''.join(labels)}concat=n={len(labels)}:v=1:a=0[v]"
    # The animation's own sounds go under the voice.
    hits = [(s + at, name) for s, _, clip in spans for at, name in SOUNDS[clip.stem.split("__")[1]]]
    mix = ["[0:a]anull[voice]"]
    for k, (at, name) in enumerate(hits):
        inputs += ["-i", str(MOTION / "public" / "sfx" / f"{name}.wav")]
        mix.append(f"[{len(spans) + 1 + k}:a]adelay={int(at * 1000)}:all=1,volume=0.6[s{k}]")
    mix.append("[voice]" + "".join(f"[s{k}]" for k in range(len(hits))) + f"amix=inputs={len(hits) + 1}:normalize=0:duration=first[a]")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *inputs, "-filter_complex", graph + ";" + ";".join(mix), "-map", "[v]", "-map", "[a]",
                    "-c:v", "libx264", "-crf", "16", "-preset", "fast", "-c:a", "aac", "-b:a", "256k", str(out)], check=True)


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    work = Path(args[0]).resolve()
    cut = work / "cut.mp4"
    orig = work / "cut.orig.mp4"
    if not orig.exists():
        cut.replace(orig)
    fps = json.loads((work / "props.json").read_text())["fps"]
    spans = []
    for k, spec in enumerate(args[1:]):
        when, variant = spec.split(":")
        s, e = (float(x) for x in when.split("-"))
        clip = render_clip(variant, e - s, fps, work / f"cutaway-{k}__{variant}.mp4")
        spans.append((s, e, clip))
    splice(orig, spans, cut, fps)
    render_props(work)
    return 0


if __name__ == "__main__":
    sys.exit(main())
