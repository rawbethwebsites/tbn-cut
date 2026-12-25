# TBN Cut

Free, local video editor: folder of raw talking-head videos + a template -> finished 9:16 shorts.

## Install on another Mac (Apple silicon, Homebrew)

```bash
git clone https://github.com/rawbethwebsites/tbn-cut.git ~/tbn-cut
cd ~/tbn-cut && ./install.sh
```

It installs ffmpeg, Node, Ollama and the Python packages, downloads the free models (about 7 GB), and adds the
`tbn-cut` skill to Claude Code. Then double-click `Open TBN Cut.command`, or ask Claude "edit my video with TBN Cut".
Pick other Ollama models with `TBN_CUT_VISION_MODEL=... TBN_CUT_EDITOR_MODEL=... ./install.sh`.

```bash
~/.ai-video-editor/venv/bin/python -m tbncut.run "<folder>" --template tbn-house
```

Steps (all cached per video in `output/<folder>/<video>/`):
1. `transcribe.py` faster-whisper (local) -> words with timestamps
2. `cuts.py` rules: drop fillers, pauses, false starts, mumbles
3. `gemma.py` local Gemma 4 (Ollama) scores each line (topic-aware) and each frame (3x3 sheets)
4. `edit.py` pick to the template length, strongest line first, face-centred crop, punch-ins,
   word-by-word captions (drawn with PIL; this ffmpeg has no subtitle filter), loudness -14 LUFS
5. `edit.json` lists every kept and dropped line and why

Templates live in `templates/`. Creator measurements (creator-teardown skill) live in `creator-teardowns/`.

## Sound

The graphics' sound effects come from [earshot](https://github.com/Leonxlnx/earshot)'s sound bank (pure DSP,
offline, audited, the same bytes every time) — not from the old ffmpeg-synthesised placeholders.

```bash
python -m tbncut.sfx build            # render motion/public/sfx/*.wav from motion/sfx-kit.json
python -m tbncut.sfx check --listen   # audit them, and ask earshot what they sound like
python -m tbncut.sfx listen "<finished short.mp4>"   # events, sync to the cuts, loudness
```

`motion/sfx-kit.json` names one bank sound per role (tick, pop, impact, whoosh) with its mix level;
`motion/public/sfx/PACK.json` records what was rendered, measured and checked. Change a sound by editing
the kit and running `build` again.

Every graphic now gets its own sound from earshot's full bank (`tbncut/soundbank.py`). The same edit always gets the
same sounds, nothing repeats until a type runs out, and a take that fails its audit is skipped. Without earshot, edits
fall back to the fixed pack.

An Openverse bed: set `"music": "openverse:calm piano"` under a template's `style`. Only commercial-use, edits-allowed
licences are used, and `<video>.credits.md` lands beside the video: its credit line must go out with the post. If
Openverse is down the edit goes out with no bed and says so.

Every render gets a sound check, saved as `<video>.sound.json`: pass, fail or not checked, with what earshot heard.
A fail flags the video and never deletes it. Run it by hand with `python -m tbncut.soundbank report <video>`.

For a client film that needs **real recorded** sound — foley, ambience, a licensed music edit, mastering,
credits — use the `real-sound` agent skill (installed in `~/.claude/skills/real-sound`), which sources from
Freesound / Mixkit with licence checks and mixes to picture. earshot is how any of it gets verified: never
say a soundtrack works without an earshot reading behind it.

## The Mac app

`app/scripts/make-app.sh` builds **TBN Cut.app** into your own Applications folder (needs Apple's command line tools). It opens the editor, My videos and a Claude chat in one window, starts the engine by itself, and closes it on quit unless a video is still being made. Run the script again if you move this folder. macOS asks once per build whether it may use your drives: the clips are there, so press Allow.

- **Claude chat** runs your own Claude Code with TBN Cut's buttons and nothing else. It sends your messages, the words and the shot descriptions, never the videos.
- **Saving** always waits for your click.
- **From Claude Code:** `claude mcp add -s user tbn-cut -e PYTHONPATH="$PWD" -- ~/.ai-video-editor/venv/bin/python -m tbncut.mcp`. The app has to be open.

## Licence

TBN Cut is free to use, change and share, including in paid work, under the [MIT licence](LICENSE). These parts have their own terms:

- **The Boost Nation's name and logos** (`motion/public/brand/`) aren't covered. Use your own brand in your videos.
- **Remotion** draws the graphics and isn't included here; the installer downloads it. It is free for individuals, non-profits and companies with up to 3 employees. Bigger companies need [a Remotion licence](https://www.remotion.dev/docs/license/pricing).
- **Poppins** font: SIL Open Font License (`motion/public/fonts/Poppins-OFL.txt`).
- **The sound pack** was made with earshot, and some transitions come from gl-transitions. Both are MIT (`LICENSES/`).
