"""Editing the subtitles, as pure functions. words: [{"w", "s", "e"}] by time; lines: [first, past-last] word numbers.

Every function returns new lists and leaves the old ones alone."""
from .studio_edits import EditError

WORD_SECONDS = 0.4       # how long an added word gets when there's room
SHORTEST_WORD = 0.12     # less than this can't be read
MAX_WORDS = 40


def _typed(text) -> list[str]:
    words = str(text or "").split()
    if len(words) > MAX_WORDS:
        raise EditError("That's a lot of words for one line. Split it up.")
    return words


def _spread(texts: list[str], start: float, end: float, keep: dict | None = None) -> list[dict]:
    """Words shared out over the time, longer words getting more of it."""
    if (end - start) / len(texts) < SHORTEST_WORD:
        raise EditError("There isn't enough time here for that many words. Use fewer.")
    weights, out, at = [len(t) + 2 for t in texts], [], start
    for t, w in zip(texts, weights):
        to = at + (end - start) * w / sum(weights)
        out.append({**(keep or {}), "w": t, "s": round(at, 3), "e": round(to, 3)})
        at = to
    return out


def _join(groups: list[list[dict]]) -> tuple[list[dict], list[list[int]]]:
    words, lines = [], []
    for g in groups:
        if g:
            lines.append([len(words), len(words) + len(g)])
            words = [*words, *g]
    return words, lines


def _groups(words: list[dict], lines: list[list[int]]) -> list[list[dict]]:
    return [words[a:z] for a, z in lines if z > a]


def set_line(words: list[dict], lines: list[list[int]], k: int, text, total: float) -> tuple[list[dict], list[list[int]]]:
    """Line k says `text` now; no text takes it away. The same number of words keep their own timing. More words than
    before may use the quiet time up to the next line."""
    groups = _groups(words, lines)
    if not isinstance(k, int) or not 0 <= k < len(groups):
        raise EditError("Pick a line first.")
    old, typed = groups[k], _typed(text)
    if not typed:
        new = []
    elif len(typed) == len(old):
        new = [{**w, "w": t} for w, t in zip(old, typed)]
    else:
        start, end = old[0]["s"], old[-1]["e"]
        free = groups[k + 1][0]["s"] if k + 1 < len(groups) else total
        if len(typed) > len(old):
            end = max(end, min(free, start + WORD_SECONDS * len(typed)))
        keep = {"y": old[0]["y"]} if "y" in old[0] else None  # a line placed higher or lower stays there
        new = _spread(typed, start, end, keep)
    return _join([new if j == k else g for j, g in enumerate(groups)])


def add_line(words: list[dict], lines: list[list[int]], text, at, total: float) -> tuple[list[dict], list[list[int]]]:
    """A new line from `at` seconds, in the quiet time there. Inside a sung line it starts when that line ends."""
    typed = _typed(text)
    if not typed:
        raise EditError("Type some words first.")
    if not isinstance(at, (int, float)) or isinstance(at, bool) or not 0 <= at <= total:
        raise EditError("Pick a place in the video first.")
    groups = _groups(words, lines)
    before = [g for g in groups if g[0]["s"] <= at]
    after = groups[len(before):]
    start = max([at, *(g[-1]["e"] for g in before)])
    free = after[0][0]["s"] if after else total
    if (free - start) / len(typed) < SHORTEST_WORD:
        raise EditError("There's no quiet space here. Add your words to the line that's already there.")
    return _join([*before, _spread(typed, start, min(free, start + WORD_SECONDS * len(typed))), *after])
