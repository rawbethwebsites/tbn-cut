"""Music teaser mode: a folder of any footage + the song file -> beat-cut teasers (15 s and 30 s) for posting.

1. Song: exact tempo and a straight beat grid, and a loudness curve.
2. Hook: the window of each length that is loudest and starts on a lift (a chorus or drop coming in), on a bar line.
3. Cuts: every cut lands on a beat; 2 beats per cut where the song is loud, 4 where it's calm.
4. Shots: each cut gets the best unused moment from the clips (movement x Gemma's "would this look good in a
   music teaser" score), never the same clip twice in a row, spread across the whole folder. Every shot is
   checked on 3 frames from inside it before it's used (teaser_shots.py).
5. Lyrics: Whisper on the hook (or the artist's typed lyrics on Whisper's timing), shown as captions on the beat,
   each word in a colour taken from the shot it's sung over (the artist's outfit, else the scene).
   The song's own audio is the only sound.
"""
import json
import re
import subprocess
from pathlib import Path

import numpy as np

from .teaser_shots import MOTION_FPS, assign, check_shot, shot_look, shot_score  # noqa: F401 (re-exported)
from .workout import MUSIC_EXT, action_box, motion_curve

FPS = 30
ENERGY_FPS = 10.0
LIFT_SECONDS = 4.0        # how far either side of a start we compare loudness to spot a section coming in
# Whisper makes these up over instrumentals; they're never lyrics in a 15-30 s hook.
HALLUCINATIONS = re.compile(r"thank(s| you) for watching|subscribe|♪|\[music\]|\(music\)", re.I)


# ---------- song ----------

def find_song(folder: Path) -> Path:
    """The song file in the folder (or folder/music). Unlike workout mode there is no house track to fall back on."""
    for d in (folder, folder / "music"):
        if d.is_dir():
            for p in sorted(d.iterdir()):
                if p.suffix.lower() in MUSIC_EXT and not p.name.startswith("."):
                    return p
    raise RuntimeError("no song file in the folder: add the track as .mp3, .wav, .m4a, .aac or .flac")


ONSET_HOP = 128           # ~5.8 ms steps at 22050 Hz: fine enough that a tempo error can't add up over a hook


KICK_HZ = 150            # below this: kick, sub and bass, the hits a cut should land on
BURST_FROM, BURST_TO = 0.35, 0.85  # where in the teaser a burst of flashes may land (share of its length)
BIG_HIT = 1.6            # a neighbouring beat must hit this much harder to pull a cut onto it


def onset_envelope(song: Path, low_only: bool = False) -> tuple[np.ndarray, float]:
    """Where new sound starts (rises in log loudness), and its frames per second. low_only: kick and bass only."""
    sr = 22050
    band = ["-af", f"lowpass=f={KICK_HZ}"] if low_only else []
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(song), *band, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(pcm, dtype=np.float32)
    n = len(x) // ONSET_HOP
    if n < 10:
        raise RuntimeError(f"{song.name}: no audio")
    env = np.sqrt((x[:n * ONSET_HOP].reshape(n, ONSET_HOP) ** 2).mean(axis=1) + 1e-9)
    onset = np.maximum(0, np.diff(np.log(env + 1e-6), prepend=0))
    return np.convolve(onset, np.ones(3) / 3, mode="same"), sr / ONSET_HOP


def beat_grid(onset: np.ndarray, fps: float, lo_bpm: float = 80, hi_bpm: float = 160) -> dict:
    """Rough tempo from the autocorrelation, then the exact tempo and phase: of the tempos within 2% of it (in steps
    far finer than a frame), the one whose grid lines up with the most hits over the whole song. The grid stays
    straight: nudging each beat onto its nearest hit pulled cuts onto vocal chops and off the kick on a real song."""
    x = onset - onset.mean()
    ac = np.correlate(x, x, mode="full")[len(x) - 1:]
    lags = np.arange(int(fps * 60 / hi_bpm), int(fps * 60 / lo_bpm) + 1)
    rough = float(lags[np.argmax(ac[lags])]) / fps
    wide = np.maximum.reduce([np.roll(onset, k) for k in range(-2, 3)])  # a hit a frame or two off still counts
    dur = len(onset) / fps
    best = (-1.0, rough, 0.0)
    for period in np.linspace(rough * 0.98, rough * 1.02, 161):
        phases = np.arange(0, period, 1 / fps)
        n = int((dur - period) / period)
        idx = np.clip(np.round((phases[:, None] + np.arange(n)[None, :] * period) * fps).astype(int), 0, len(onset) - 1)
        score = wide[idx].sum(axis=1)
        k = int(np.argmax(score))
        if score[k] > best[0]:
            best = (float(score[k]), float(period), float(phases[k]))
    _, period, phase = best
    out = [round(phase + i * period, 3) for i in range(int((dur - phase) / period))]
    return {"bpm": round(60 / period, 1), "beats": out, "duration": round(dur, 2)}


def beat_strength(onset: np.ndarray, fps: float, beats: list[float]) -> list[float]:
    """How hard each beat hits (strongest onset within 2 frames of it), 0-1 over the song."""
    vals = []
    for b in beats:
        i = int(round(b * fps))
        seg = onset[max(0, i - 2):i + 3]
        vals.append(float(seg.max()) if len(seg) else 0.0)
    top = max(vals) if vals and max(vals) > 0 else 1.0
    return [round(v / top, 3) for v in vals]


def song_beats(song: Path, cache: Path) -> dict:
    if cache.exists():
        return json.loads(cache.read_text())
    onset, fps = onset_envelope(song)
    out = beat_grid(onset, fps)
    low, _ = onset_envelope(song, low_only=True)
    out["strength"] = beat_strength(low, fps, out["beats"])
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(out))
    return out


def energy_curve(song: Path, cache: Path) -> list[float]:
    """Loudness ENERGY_FPS times a second, 0-1 (5th to 95th percentile)."""
    if cache.exists():
        return json.loads(cache.read_text())
    sr = 22050
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(song), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(pcm, dtype=np.float32)
    hop = int(sr / ENERGY_FPS)
    n = len(x) // hop
    if n == 0:
        raise RuntimeError(f"{song.name}: no audio")
    rms = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-9)
    db = 20 * np.log10(rms)
    lo, hi = np.percentile(db, 5), np.percentile(db, 95)
    out = [round(float(v), 3) for v in np.clip((db - lo) / max(hi - lo, 1e-6), 0, 1)]
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(out))
    return out


def _mean(energy: list[float], t0: float, t1: float) -> float:
    a, z = max(0, int(t0 * ENERGY_FPS)), min(len(energy), int(t1 * ENERGY_FPS))
    return float(np.mean(energy[a:z])) if z > a else 0.0


def hook_window(beat_times: list[float], energy: list[float], seconds: float, beats_per_bar: int = 4) -> tuple[float, float]:
    """(start, end) of the best `seconds` of the song, from a beat to a beat about `seconds` later.
    Score = how loud the window is + how much louder its first bars are than the bars before (a section coming in).
    Every beat is tried, not only every 4th: which beat is "one" is a guess, and a hook that starts half a second
    into the chorus misses its first word."""
    if len(beat_times) < 2:
        raise RuntimeError("couldn't find a beat in the song")
    period = float(np.median(np.diff(beat_times)))  # not just the first gap: beats are nudged onto their hits
    n_beats = max(beats_per_bar, int(round(seconds / period)))
    song_end = len(energy) / ENERGY_FPS
    best, best_score = None, -1.0
    for i in range(0, len(beat_times) - n_beats):
        s, e = beat_times[i], beat_times[i + n_beats]
        if e > song_end - 0.2:
            break
        # before the song starts isn't a quiet verse: no "section coming in" bonus in the first seconds
        lift = _mean(energy, s, s + LIFT_SECONDS) - _mean(energy, s - LIFT_SECONDS, s) if s >= LIFT_SECONDS else 0.0
        score = _mean(energy, s, e) + 0.6 * max(0.0, lift)
        if score > best_score:
            best, best_score = (s, e), score
    if best is None:  # song shorter than the teaser: use all of it
        best = (beat_times[0], beat_times[-1])
    return round(best[0], 3), round(best[1], 3)


def plan_cuts(beat_times: list[float], energy: list[float], start: float, end: float,
              fast: int = 2, slow: int = 4, strength: list[float] | None = None) -> list[float]:
    """Cut points (seconds from `start`, first 0, last the window length), each on a beat and snapped to a frame.
    Where the song is louder than the window's median, cut every `fast` beats, else every `slow`. A cut moves to any
    beat from just after the last cut to one past the planned one when that beat's kick/bass hits much harder
    (a drop on an odd beat, mid-bar, gets its cut)."""
    keep = [k for k, b in enumerate(beat_times) if start - 0.01 <= b <= end + 0.01]
    inside = [beat_times[k] for k in keep]
    hit = [strength[k] for k in keep] if strength and len(strength) == len(beat_times) else [0.0] * len(inside)
    if len(inside) < 2:
        return [0.0, round(end - start, 3)]
    loud = np.median([_mean(energy, inside[k], inside[k + 1]) for k in range(len(inside) - 1)])
    cuts, i = [0.0], 0
    while i < len(inside) - 1:
        step = fast if _mean(energy, inside[i], inside[min(i + fast, len(inside) - 1)]) > loud else slow
        j = min(i + step, len(inside) - 1)
        # the hardest-hitting beat from one after the last cut to one past the planned cut takes the cut when it
        # hits much harder than the planned beat (drops land on odd beats, mid-bar)
        span = range(i + 1, min(j + 2, len(inside) - 1))
        if span:
            k = max(span, key=lambda b: hit[b])
            if hit[k] > BIG_HIT * max(hit[j], 0.05):
                j = k
        i = j
        if len(inside) - 1 - i < fast:  # never leave a sliver at the end
            i = len(inside) - 1
        cuts.append(round(inside[i] - start, 3))
    return [round(round(c * FPS) / FPS, 3) for c in cuts]


def add_burst(cuts: list[float], beat_times: list[float], start: float, strength: list[float] | None,
              flashes: int = 4) -> list[float]:
    """A run of half-beat flashes leading into the hardest hit in the middle of the teaser, the way current
    Afrobeats videos break up a steady cut (measured on four, Dec 2026: 0.21-0.36 s flashes between ~1.2 s shots).
    Returns new cut points; unchanged when there's no strength to go by or no room for the run."""
    if flashes < 2 or not strength or len(strength) != len(beat_times) or len(beat_times) < 2:
        return list(cuts)
    half = float(np.median(np.diff(beat_times))) / 2
    total, run = cuts[-1], flashes * half
    frame = 1 / FPS

    def hit(cut: float) -> float:
        k = min(range(len(beat_times)), key=lambda i: abs(beat_times[i] - start - cut))
        return strength[k]

    landings = [c for c in cuts[1:-1] if BURST_FROM * total <= c <= BURST_TO * total and c - run >= cuts[1]]
    if not landings:
        return list(cuts)
    land = max(landings, key=hit)
    first = land - run
    run_cuts = [round(round((first + k * half) * FPS) / FPS, 3) for k in range(flashes)]
    # a cut just before the run would leave a sliver: the run's first flash takes its place
    kept = [c for c in cuts if c <= 0 or c < first - half - frame or c >= land - frame]
    return sorted({*kept, *run_cuts})


# ---------- lyrics ----------

def lyrics(song: Path, start: float, end: float, cache: Path) -> list[dict]:
    """Sung words inside the window, timed from the window start: [{"w", "s", "e"}]."""
    if cache.exists():
        return json.loads(cache.read_text())
    from . import transcribe
    clip = cache.with_suffix(".wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", str(song),
                    "-ac", "1", "-ar", "16000", str(clip)], check=True)
    # No voice-activity filter: it throws away sung lines. No carried-over context: it makes Whisper repeat itself.
    segments, _ = transcribe._load().transcribe(str(clip), word_timestamps=True, vad_filter=False,
                                                condition_on_previous_text=False)
    words = []
    for seg in segments:
        if HALLUCINATIONS.search(seg.text or ""):
            continue
        for w in seg.words or []:
            if w.probability >= 0.3 and w.word.strip():
                words.append({"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3)})
    clip.unlink(missing_ok=True)
    words = transcribe.apply_vocab(words)
    cache.write_text(json.dumps(words))
    return words


def lyric_lines(words: list[dict], gap: float = 0.6, most: int = 8) -> list[list[int]]:
    """Word index ranges [k0, k1) split where the singer pauses (or every `most` words when they don't):
    lets the dashboard fix text line by line."""
    spans, k0 = [], 0
    for k in range(1, len(words) + 1):
        if k == len(words) or words[k]["s"] - words[k - 1]["e"] > gap or k - k0 >= most:
            spans.append([k0, k])
            k0 = k
    return spans if words else []


MISSED_WORD_SECONDS = 0.15  # room needed before the first heard word to put in each word Whisper missed there


def _key(w: str) -> str:
    return re.sub(r"[^a-z0-9]", "", w.lower())


def find_lyrics_file(folder: Path, song: Path) -> Path | None:
    """The real lyrics, typed by the artist: "<song name>.txt" or "lyrics.txt" beside the clips, one sung line per line."""
    for p in (folder / f"{song.stem}.txt", song.with_suffix(".txt"), folder / "lyrics.txt"):
        if p.exists():
            return p
    return None


def fit_lyrics(heard: list[dict], text: str) -> tuple[list[dict], list[list[int]]]:
    """Put the real lyrics on Whisper's timings. The heard words are lined up with the typed ones (difflib):
    matching words keep their timing, misheard stretches share theirs out over the right words, words Whisper
    missed squeeze into the gap. Only the part of the lyrics that was sung in this window is used; words sung
    after the typed lines run out stay as Whisper heard them, in lines of their own (they used to be taken as
    a mishearing of the last typed word, which then hung on screen for the rest of the teaser).
    Returns (words, line spans): one span per typed line, then the heard-only lines."""
    lines = [l.split() for l in text.splitlines() if l.strip()]
    typed = [(w, li) for li, l in enumerate(lines) for w in l]
    if not heard or not typed:
        return heard, lyric_lines(heard)
    import difflib
    sm = difflib.SequenceMatcher(None, [_key(w["w"]) for w in heard], [_key(w) for w, _ in typed], autojunk=False)
    blocks = [b for b in sm.get_matching_blocks() if b.size]
    if not blocks or sum(b.size for b in blocks) < max(2, len(heard) // 4):
        return heard, lyric_lines(heard)  # these lyrics aren't what's sung here: keep what was heard
    first, last = blocks[0], blocks[-1]
    line_of = [li for _, li in typed]
    # whole typed lines from the first to the last one heard, but no further out than the heard words reach
    lo = max(line_of.index(line_of[first.b]), first.b - first.a)
    missed = lo - line_of.index(line_of[first.b])
    if first.a == 0 and missed and heard[0]["s"] >= MISSED_WORD_SECONDS * missed:  # the line's first words were
        lo -= missed                                                                # sung, just not heard
    end_line = line_of[last.b + last.size - 1]
    hi = min(len(typed) - line_of[::-1].index(end_line), last.b + last.size + (len(heard) - last.a - last.size))
    # heard words past the end of the typed lines in use: the typed words still to come, then the rest is extra
    tail_from = min(len(heard), last.a + last.size + max(0, hi - (last.b + last.size)))
    extra, heard = heard[tail_from:], heard[:tail_from]
    sm = difflib.SequenceMatcher(None, [_key(w["w"]) for w in heard], [_key(w) for w, _ in typed[lo:hi]], autojunk=False)
    out = []
    for op, a0, a1, b0, b1 in sm.get_opcodes():
        new = typed[lo + b0:lo + b1]
        if op == "equal":
            out += [{"w": w, "s": h["s"], "e": h["e"], "line": li} for (w, li), h in zip(new, heard[a0:a1])]
        elif new:
            if a1 > a0:  # misheard: the right words share the wrong ones' time
                s0, e1 = heard[a0]["s"], heard[a1 - 1]["e"]
            elif out:  # missed: share the word before's time and the gap after it
                prev = out.pop()
                new = [(prev["w"], prev["line"])] + new
                s0, e1 = prev["s"], heard[a0]["s"] if a0 < len(heard) else prev["e"] + 0.3 * len(new)
            else:  # missed at the very start: the gap before the first heard word
                s0 = 0.0
                e1 = heard[0]["s"] if heard else 0.3 * len(new)
            step = (e1 - s0) / len(new)
            out += [{"w": w, "s": round(s0 + i * step, 3), "e": round(s0 + (i + 1) * step, 3), "line": li}
                    for i, (w, li) in enumerate(new)]
    for n, (a, z) in enumerate(lyric_lines(extra)):
        out += [{**w, "line": len(lines) + n} for w in extra[a:z]]
    spans, k0 = [], 0
    for k in range(1, len(out) + 1):
        if k == len(out) or out[k]["line"] != out[k - 1]["line"]:
            spans.append([k0, k])
            k0 = k
    return [{"w": w["w"], "s": w["s"], "e": w["e"]} for w in out], spans


# ---------- shots ----------

# ---------- run ----------

def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _load_clips(videos: list[Path], out_dir: Path, log) -> list[dict]:
    from . import edit, library
    clips = []
    for k, v in enumerate(videos):
        never = library.never_spans(v.name)
        if any(a <= 0 and b == float("inf") for a, b in never):
            log(f"{v.name}: SKIPPED family, or marked never to use")
            continue
        info = edit.probe(v)
        if info["dur"] < 1.5:
            log(f"{v.name}: SKIPPED only {info['dur']:.1f}s long")
            continue
        shared = out_dir / v.stem
        log(f"{v.name}: measuring movement and asking Gemma which moments look best")
        clips.append({"k": k, "name": v.name, "dur": info["dur"], "video": v, "shared": shared, "never": never,
                      "motion": motion_curve(v, shared / "motion.json"), "look": shot_look(v, shared)})
    if not clips:
        raise RuntimeError("no usable video clips in the folder")
    return clips


def _loudness(audio: Path, start: float = 0.0, total: float | None = None) -> float:
    """Integrated loudness (LUFS) of a stretch of audio."""
    span = ["-ss", f"{start:.3f}"] + (["-t", f"{total:.3f}"] if total else [])
    r = subprocess.run(["ffmpeg", "-hide_banner", *span, "-i", str(audio), "-af", "loudnorm=print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr)
    if not m:
        raise RuntimeError(f"couldn't measure the loudness of {audio.name}")
    return float(json.loads(m.group(0))["input_i"])


TARGET_LUFS = -14.0
LEVEL_ROUNDS = 6
LEVEL_OVERSHOOT = 1.25    # the limiter eats some of each gain step, so ask for a bit more


def _level_hook(song: Path, start: float, total: float, work: Path) -> Path:
    """The hook as a WAV at -14 LUFS with peaks held under the final master's limiter. Steady gain, then a
    limiter; limiting sharp drums (demos, rough mixes) costs loudness, so gain + limit repeats until it lands.
    Without this a quiet verse at the start of a 30 s cut, or a peaky mix, ended up near -16 LUFS."""
    src = work / "hook-src.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-t", f"{total:.3f}", "-i", str(song),
                    "-af", "aresample=48000,aformat=sample_fmts=flt:channel_layouts=stereo", str(src)], check=True)
    cur = src
    for k in range(LEVEL_ROUNDS):
        gap = TARGET_LUFS - _loudness(cur)
        if k > 0 and abs(gap) < 0.5:  # round 0 always runs: a hook already at -14 can still peak over 0 dB
            break
        nxt = work / f"hook-{k}.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(cur), "-af",
                        f"volume={max(-20.0, min(20.0, gap * LEVEL_OVERSHOOT)):.2f}dB,alimiter=limit=0.6:attack=1:release=60:level=disabled",
                        "-c:a", "pcm_f32le", str(nxt)], check=True)
        cur = nxt
    return cur


def _lay_song(silent_cut: Path, song: Path, start: float, total: float, out: Path) -> Path:
    """The song is the only sound: the levelled hook, a tiny fade in so it doesn't click, a 1 s fade out.
    Returns the finished song track (WAV), which the final render puts on as is."""
    hook = _level_hook(song, start, total, out.parent)
    track = out.parent / "song.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(hook), "-af",
                    f"afade=t=in:d=0.05,afade=t=out:st={max(0, total - 1.0):.3f}:d=1.0,apad=whole_dur={total:.3f}",
                    "-t", f"{total:.3f}", "-c:a", "pcm_s24le", str(track)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(silent_cut), "-i", str(track), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-t", f"{total:.3f}", str(out)], check=True)
    return track


def make_one(videos: list[Path], clips: list[dict], song: Path, bt: dict, energy: list[float], seconds: float,
             folder: Path, tpl: dict, out_dir: Path, log) -> Path:
    from . import edit, motion
    t = tpl.get("teaser", {})
    # same layout as the other modes ("<name>/<style>/edit.json") so the dashboard finds the report and Fix text works
    work = out_dir / f"{folder.name} - teaser {int(seconds)}s" / f"{_slug(tpl['name'])}{tpl.get('_variant', '')}"
    work.mkdir(parents=True, exist_ok=True)
    start, end = hook_window(bt["beats"], energy, seconds, t.get("beats_per_bar", 4))
    cuts = plan_cuts(bt["beats"], energy, start, end, t.get("fast_beats", 2), t.get("slow_beats", 4), bt.get("strength"))
    cuts = add_burst(cuts, bt["beats"], start, bt.get("strength"), t.get("burst_flashes", 0))
    total = cuts[-1]
    lengths = [round(b - a, 3) for a, b in zip(cuts, cuts[1:])]
    log(f"{int(seconds)}s teaser: song {start:.1f}-{end:.1f}s, {len(lengths)} cuts on the beat")
    chosen = assign(clips, lengths, check_shot if t.get("check_shots", True) else None,
                    log=lambda m: log(f"{int(seconds)}s teaser: {m}"))
    log(f"{int(seconds)}s teaser: {sum(p['checked'] for p in chosen)} of {len(chosen)} shots checked frame by frame")
    for p in chosen:
        p["focus"] = action_box(videos[p["src"]], p["cs"], p["ce"])
    silent_cut = edit.render(videos, chosen, {**tpl, "captions": {"on": False}}, work, work / "cut_raw.mp4")
    cut = work / "cut.mp4"
    track = _lay_song(silent_cut, song, start, total, cut)
    words = lyrics(song, start, end, work / "lyrics.json") if t.get("lyrics", True) else []
    typed = find_lyrics_file(folder, song)
    words, spans = fit_lyrics(words, typed.read_text()) if typed and words else (words, lyric_lines(words))
    if typed:
        log(f"{int(seconds)}s teaser: lyrics from {typed.name}")
    style = {**motion.DEFAULT_STYLE, **tpl.get("style", {})}
    shot_colours = []
    if t.get("match_colours", True) and words:
        from . import teaser_color
        found = [teaser_color.shot_colour(videos[p["src"]], (p["cs"] + p["ce"]) / 2,
                                          out_dir / videos[p["src"]].stem / "teaser_colours.json") for p in chosen]
        shot_colours = [f["hex"] for f in found]
        words = teaser_color.colour_words(words, cuts, shot_colours)
        style["accent"] = max(set(shot_colours), key=shot_colours.count)  # anything else accented follows the footage
        log(f"{int(seconds)}s teaser: lyric colours from the footage: " +
            ", ".join(f"{f['hex']} ({f['from']})" for f in found))
    log(f"{int(seconds)}s teaser: " + (f"{len(words)} lyric words heard" if words else "no lyrics heard, picture only"))
    props = {"video": "", "fps": FPS, "durationInFrames": int(round(total * FPS)), "cuts": cuts[1:-1],
             "words": [w for w in words if w["s"] < total], "beats": [], "lines": spans,
             "style": style, "face": None}
    (work / "props.json").write_text(json.dumps(props))
    final = out_dir / f"{folder.name} - teaser {int(seconds)}s - {tpl['name']}.mp4"
    (work / "render.json").write_text(json.dumps({"cut": str(cut), "out": str(final), "music": "", "audio": str(track)}))
    motion.render_props(work)
    (work / "edit.json").write_text(json.dumps({
        "videos": [str(v) for v in videos], "template": tpl["name"], "output": str(final), "seconds": total,
        "song": str(song), "bpm": bt["bpm"], "hook": [start, end], "lyrics": " ".join(w["w"] for w in words),
        "kept": [{"clip": videos[p["src"]].name, "t": f"{p['cs']:.2f}-{p['ce']:.2f}", "score": p["score"],
                  "check": p["check"], **({"colour": shot_colours[i]} if shot_colours else {})}
                 for i, p in enumerate(chosen)],
        "dropped": [], "topic": "music teaser"}, indent=2))
    log(f"done -> {final.name}")
    return final


def run(videos: list[Path], folder: Path, tpl: dict, out_dir: Path, log) -> list[Path]:
    song = find_song(folder)
    log(f"song: {song.name}")
    shared = out_dir / f"{folder.name} - teaser"
    shared.mkdir(parents=True, exist_ok=True)
    bt = song_beats(song, shared / f"{_slug(song.stem)}.beats.json")
    energy = energy_curve(song, shared / f"{_slug(song.stem)}.energy.json")
    log(f"song: {bt['bpm']} bpm, {bt['duration']:.0f}s long")
    clips = _load_clips(videos, out_dir, log)
    made = []
    for seconds in tpl.get("teaser", {}).get("lengths", [15, 30]):
        try:
            made.append(make_one(videos, clips, song, bt, energy, float(seconds), folder, tpl, out_dir, log))
        except Exception as e:  # one length failing shouldn't lose the other
            log(f"{seconds}s teaser: FAILED {e}")
    if not made:
        raise RuntimeError("no teaser was made")
    return made
