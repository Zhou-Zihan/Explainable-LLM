"""Source traceability: exact or near-exact matches of tuple elements in the case and response text."""
import re
from difflib import SequenceMatcher

from .text import norm, tokens

_WORD = re.compile(r"[A-Za-z0-9α-ωΑ-Ω][A-Za-z0-9α-ωΑ-Ω'\-/%.]*")


def _stem(w):
    for suf in ("ing", "es", "ed", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def _stems(s):
    return {_stem(t) for t in tokens(s)}


def find_spans(element, text, max_spans=3):
    """Character spans in text that match the element (exact phrase, or a word window with high overlap)."""
    if not text or not element:
        return []
    spans = []
    words = []
    for m in _WORD.finditer(text):
        w = m.group(0).rstrip(".")
        words.append((m.start(), m.start() + len(w), w))
    target = norm(element)
    tset = _stems(element)
    if not tset:
        return []
    n = len(target.split())
    for size in sorted({max(1, n - 1), n, n + 1, n + 2}):
        for i in range(len(words) - size + 1):
            win = words[i:i + size]
            phrase = norm(" ".join(w[2] for w in win))
            wset = _stems(phrase)
            if not wset:
                continue
            overlap = len(tset & wset) / len(tset)
            ratio = SequenceMatcher(None, target, phrase).ratio()
            if ratio >= 0.85 or (len(tset) >= 2 and overlap >= 0.75 and ratio >= 0.6) or \
                    (len(tset) == 1 and size == 1 and wset == tset):
                s, e = win[0][0], win[-1][1]
                if not any(s < b and e > a for a, b, _ in spans):
                    spans.append((s, e, ratio))
    spans.sort(key=lambda x: -x[2])
    return sorted([(a, b) for a, b, _ in spans[:max_spans]])
