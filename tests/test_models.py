import io
import unittest
from contextlib import redirect_stdout

from tbncut import gemma, story


class PickModel(unittest.TestCase):
    def _pick(self, wanted, have):
        out = io.StringIO()
        with redirect_stdout(out):
            return gemma.pick(wanted, have), out.getvalue()

    def test_uses_the_wanted_model_when_it_is_there(self):
        self.assertEqual(self._pick("mine:latest", {"mine"}), ("mine:latest", ""))

    def test_a_deleted_model_falls_back_and_says_so(self):
        model, said = self._pick("deleted", {gemma.STANDARD})
        self.assertEqual(model, gemma.STANDARD)
        self.assertIn("isn't on this Mac", said)

    def test_no_model_at_all_is_a_loud_warning(self):
        self.assertIn("WITHOUT AI", self._pick("deleted", {"other"})[1])

    def test_ollama_off_keeps_the_wanted_model(self):
        self.assertEqual(self._pick("mine", None), ("mine", ""))

    def test_a_failed_answer_warns_once(self):
        gemma._warned = False
        out = io.StringIO()
        with redirect_stdout(out):
            gemma.warn("x", RuntimeError("404"))
            gemma.warn("x", RuntimeError("404"))
        self.assertEqual(out.getvalue().count("WARNING"), 1)


if __name__ == "__main__":
    unittest.main()
