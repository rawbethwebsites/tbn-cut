import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tbncut import soundbank

SOUNDS = [{"id": f"pop/{i}", "category": "pop", "dur_s": 0.2, "kinds": ["pop"]} for i in range(6)] + [
    {"id": f"whoosh_fast/{i}", "category": "whoosh_fast", "dur_s": 0.5, "kinds": ["whoosh.short"]} for i in range(3)] + [
    {"id": "glitch/a", "category": "glitch", "dur_s": 0.2, "kinds": ["pop"]},
    {"id": "pop/long", "category": "pop", "dur_s": 3.0, "kinds": ["pop"]}]
GOOD = {"lufs": -14.0, "true_peak_dbtp": -1.5, "clipped_samples": 0, "digital_silence_frac": 0.02}


class Picking(unittest.TestCase):
    def setUp(self):
        self.pool = soundbank.pools(SOUNDS)
        self.beats = [{"type": "keyword", "text": str(i)} for i in range(4)]

    def test_pool_leaves_out_gimmicks_and_long_sounds(self):
        self.assertEqual(len(self.pool["pop"]), 6)
        self.assertNotIn("glitch/a", self.pool["pop"])
        self.assertNotIn("pop/long", self.pool["pop"])

    def test_same_beats_same_sounds(self):
        self.assertEqual(soundbank.plan(self.beats, self.pool), soundbank.plan(self.beats, self.pool))

    def test_pool_order_does_not_change_the_picks(self):
        flipped = dict(reversed(list(self.pool.items())))
        self.assertEqual(soundbank.plan(self.beats, self.pool), soundbank.plan(self.beats, flipped))

    def test_different_edits_get_different_sounds(self):
        other = [{"type": "keyword", "text": f"other {i}"} for i in range(4)]
        self.assertNotEqual(soundbank.plan(self.beats, self.pool), soundbank.plan(other, self.pool))

    def test_no_repeat_until_the_kind_runs_out(self):
        firsts = [t[0] for t in soundbank.plan(self.beats, self.pool).values()]
        self.assertEqual(len(firsts), len(set(firsts)))

    def test_silent_beat_types_get_nothing(self):
        self.assertEqual(soundbank.plan([{"type": "reps", "text": ""}], self.pool), {})

    def test_failed_audit_moves_to_the_next_sound(self):
        with tempfile.TemporaryDirectory() as d:
            work, take = Path(d), Path(d) / "take.wav"
            take.write_bytes(b"wav")
            with mock.patch.object(soundbank, "_earshot", return_value={"sounds": SOUNDS}), \
                 mock.patch.object(soundbank, "_take", side_effect=[None, take]) as t:
                beats = soundbank.assign([{"type": "keyword", "text": "x"}], work)
            self.assertEqual(t.call_count, 2)
            self.assertEqual(beats[0]["sfx"], "sfx-00.wav")

    def test_a_failed_audit_never_causes_a_repeat(self):
        with tempfile.TemporaryDirectory() as d:
            work, take = Path(d), Path(d) / "take.wav"
            take.write_bytes(b"wav")
            beats = [{"type": "keyword", "text": str(i)} for i in range(4)]
            bad = set(soundbank.plan(beats, self.pool)[0][:1])
            picked = []
            def fake(sound, peak):
                picked.append(sound)
                return None if sound in bad else take
            with mock.patch.object(soundbank, "_earshot", return_value={"sounds": SOUNDS}), \
                 mock.patch.object(soundbank, "_take", side_effect=fake):
                soundbank.assign(beats, work)
            used = json.loads((work / "sounds.json").read_text())
            self.assertEqual(len(used), len(set(used)))

    def test_no_earshot_keeps_the_fixed_pack(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(soundbank, "_earshot", side_effect=SystemExit("no earshot")):
            beats = soundbank.assign([{"type": "keyword", "text": "x"}], Path(d))
        self.assertNotIn("sfx", beats[0])


class Beds(unittest.TestCase):
    def test_openverse_failure_gives_no_bed(self):
        with tempfile.TemporaryDirectory() as d:
            failed = mock.Mock(returncode=1, stderr="Openverse said no (500)", stdout="")
            with mock.patch.object(soundbank.subprocess, "run", return_value=failed):
                self.assertIsNone(soundbank.bed("calm piano", Path(d)))

    def test_saved_bed_comes_back_with_its_credits(self):
        with tempfile.TemporaryDirectory() as d:
            saved = Path(d) / "calm-piano"
            saved.mkdir()
            (saved / "CREDITS.md").write_text("credit")
            (saved / "01-calm.mp3").write_bytes(b"mp3")
            track, credits = soundbank.bed("Calm Piano", Path(d))
            self.assertEqual((track.name, credits.name), ("01-calm.mp3", "CREDITS.md"))


class Report(unittest.TestCase):
    def test_good_mix_passes(self):
        self.assertEqual(soundbank.problems(GOOD), [])

    def test_each_bad_mix_fails(self):
        for bad in ({"lufs": -20.0}, {"true_peak_dbtp": 0.2}, {"clipped_samples": 40}, {"digital_silence_frac": 0.6}):
            self.assertEqual(len(soundbank.problems({**GOOD, **bad})), 1, bad)

    def test_report_saves_a_failure_beside_the_video(self):
        with tempfile.TemporaryDirectory() as d:
            video = Path(d) / "edit.mp4"
            with mock.patch.object(soundbank, "_earshot", side_effect=[{**GOOD, "lufs": -30.0}, {"summary": "quiet"}]):
                got = soundbank.report(video)
            self.assertEqual(got["status"], "fail")
            self.assertEqual(json.loads(video.with_suffix(".sound.json").read_text())["heard"], "quiet")

    def test_a_broken_check_is_not_a_pass(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(soundbank, "_earshot", side_effect=RuntimeError("boom")):
            self.assertEqual(soundbank.report(Path(d) / "edit.mp4")["status"], "not checked")


if __name__ == "__main__":
    unittest.main()
