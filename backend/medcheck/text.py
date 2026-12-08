"""String normalisation and lenient matching shared by the evidence and check modules."""
import re
from difflib import SequenceMatcher

_GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "κ": "kappa"}
_STOP = {"of", "and", "or", "with", "to", "in", "for", "due", "on", "by", "the", "a", "an"}
_HEDGES = r"^(possible|possibly|suspected|likely|probable|probably|potential|presumed|rule out|r/o|history of|risk of|signs of)\s+"
_ROUTE = (r"\b(oral|orally|po|intravenous|intravenously|iv|im|intramuscular|subcutaneous|subcutaneously|sc|topical|"
          r"inhaled|nebulized|short course of|course of|low[- ]dose|high[- ]dose|therapy|treatment|administration|"
          r"initiate|initiation of|start|starting|empiric|prophylactic|prophylaxis with|continue|continued|consider|"
          r"considering|increase|increased|decrease|dose|doses|as needed|prn|use of|regimen|trial of|add|adding)\b")
_OPPOSITES = [("hyper", "hypo"), ("left", "right"), ("acute", "chronic"), ("increased", "decreased"),
              ("elevated", "low"), ("high", "low"), ("positive", "negative"), ("normal", "abnormal"),
              ("benign", "malignant"), ("upper", "lower"), ("primary", "secondary")]


def norm(s):
    s = (s or "").lower().strip()
    for g, w in _GREEK.items():
        s = s.replace(g, w)
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[^a-z0-9\- ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def concept_query(s, kind=""):
    """Turn a tuple element into a lookup query: drop hedges and, for treatments, routes and verbs."""
    q = norm(s)
    q = re.sub(_HEDGES, "", q)
    if kind.startswith("Treatment"):
        q = re.sub(_ROUTE, " ", q)
    return re.sub(r"\s+", " ", q).strip() or norm(s)


def tokens(s):
    return {t for t in norm(s).replace("-", " ").split() if t not in _STOP}


def _conflicting(a, b):
    if set(re.findall(r"\d+", a)) != set(re.findall(r"\d+", b)):
        return True
    for x, y in _OPPOSITES:
        if (re.search(rf"\b{x}", a) and re.search(rf"\b{y}", b) and not re.search(rf"\b{y}", a)) or \
           (re.search(rf"\b{y}", a) and re.search(rf"\b{x}", b) and not re.search(rf"\b{x}", a)):
            return True
    return False


def same_concept(a, b, thr=0.9):
    """Lenient match of two concept names (equal, plural, near-identical, or word containment)."""
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return False
    if na == nb or na.rstrip("s") == nb.rstrip("s"):
        return True
    if _conflicting(na, nb):
        return False
    if SequenceMatcher(None, na, nb).ratio() >= thr:
        return True
    ta, tb = tokens(a), tokens(b)
    return bool(ta and tb and (ta <= tb or tb <= ta))


def strict_concept(a, b):
    """Stricter match for confirming relations: equal (or plural), near-identical, or containment where
    the shorter name has at least two words and the longer adds at most two."""
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return False
    if na == nb or na.rstrip("s") == nb.rstrip("s"):
        return True
    if _conflicting(na, nb):
        return False
    if SequenceMatcher(None, na, nb).ratio() >= 0.92:
        return True
    ta, tb = tokens(a), tokens(b)
    short, long_ = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    return len(short) >= 2 and short <= long_ and len(long_) <= len(short) + 2
