"""Shared helpers for the tuple-extraction evaluation (Experiment A).

Mirrors the MedCheck back end (backend/app_run.py::process_text): the same
system message, the same template prompt + canned reply, and the same parser,
but uses the openai>=1.x client and reads credentials from the environment.
"""
import json
import os
import re
from itertools import combinations
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"
DATA = BACKEND / "database"


def load_env(path=REPO / ".env"):
    """Minimal .env loader (no extra dependency)."""
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def get_client():
    from openai import OpenAI
    load_env()
    return OpenAI(api_key=os.environ["OPENAI_API_KEY"],
                  base_url=os.environ.get("OPENAI_BASE_URL", "https://api.zjuqx.cn/v1"))


# ---- the nine reasoning-tuple templates (T1-T9), as in backend/system_prompt.txt
TEMPLATES = {
    "T1": ("Symptom", "Diagnosis"),
    "T2": ("Symptom", "Diagnosis", "Complication"),
    "T3": ("Symptom", "Diagnosis", "Treatment-Medication"),
    "T4": ("Symptom", "Diagnosis", "Treatment-Examination"),
    "T5": ("Symptom", "Diagnosis", "Treatment-Other"),
    "T6": ("Diagnosis", "Complication"),
    "T7": ("Diagnosis", "Treatment-Medication"),
    "T8": ("Diagnosis", "Treatment-Examination"),
    "T9": ("Diagnosis", "Treatment-Other"),
}
KEYSET_TO_TEMPLATE = {frozenset(v): k for k, v in TEMPLATES.items()}
ENTITY_TYPES = ["Symptom", "Diagnosis", "Complication",
                "Treatment-Medication", "Treatment-Examination", "Treatment-Other"]


def system_messages():
    """The fixed prefix of every MedCheck conversation."""
    system_prompt = (BACKEND / "system_prompt.txt").read_text()
    reply_prompt = (BACKEND / "reply_prompt.txt").read_text()
    return [
        {"role": "system", "content": "You're an excellent doctor. Follow the user's instructions carefully. Style your responses in Markdown."},
        {"role": "user", "content": system_prompt},
        {"role": "assistant", "content": reply_prompt},
    ]


def load_cases():
    return json.load(open(DATA / "usmle2022.json", encoding="utf-8"))


def case_to_user_message(case):
    """Single-turn input: full stem + question + lettered options."""
    opts = " ".join(f"({chr(65 + i)}) {o}" for i, o in enumerate(case["options"]))
    return f'{case["question_stem"]} {case["question"]} {opts}'


def parse_response(generated_text):
    """Same logic as app_run.process_text, but records parse failures instead of crashing."""
    matches = re.findall(r"\{.*?\}", generated_text)
    updated_text = generated_text
    tuples, failures = [], []
    for m in matches:
        try:
            item = json.loads(m)
        except json.JSONDecodeError:
            failures.append(m)
            continue
        tuples.append({k: [s.strip() for s in str(v).split(",")] for k, v in item.items()})
        updated_text = re.sub(re.escape(m), "", updated_text)
    return {"plain_text": updated_text.strip(), "reasoning_tuples": tuples, "parse_failures": failures}


# ---- normalisation and set views used for consistency / matching
_ARTICLES = re.compile(r"\b(a|an|the)\b")


_GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "κ": "kappa"}


def norm(s):
    s = s.lower().strip()
    for g, w in _GREEK.items():
        s = s.replace(g, w)
    s = re.sub(r"^(and|or)\s+", "", s)
    s = _ARTICLES.sub(" ", s)
    s = re.sub(r"[^a-z0-9\- ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def template_of(t):
    return KEYSET_TO_TEMPLATE.get(frozenset(t.keys()))


def entity_set(tuples):
    return {(k, norm(e)) for t in tuples for k, vs in t.items() for e in vs if norm(e)}


def tuple_set(tuples):
    out = set()
    for t in tuples:
        out.add(frozenset((k, frozenset(norm(e) for e in vs if norm(e))) for k, vs in t.items()))
    return out


def jaccard(a, b):
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def mean_pairwise_jaccard(sets):
    pairs = list(combinations(sets, 2))
    return sum(jaccard(a, b) for a, b in pairs) / len(pairs) if pairs else float("nan")


# ---- LLM call helper with JSON output, retries and model-specific fallbacks
def chat_json(client, model, messages, max_tokens=4096, temperature=0, retries=5):
    import time
    last, text = None, ""
    for attempt in range(retries):
        try:
            r = client.chat.completions.create(model=model, messages=messages,
                                               max_tokens=max_tokens, temperature=temperature)
            text = r.choices[0].message.content or ""
            m = re.search(r"\{.*\}|\[.*\]", text, re.S)
            if not m:
                raise ValueError(f"no JSON in response (finish={r.choices[0].finish_reason}): {text[:200]!r}")
            return json.loads(m.group(0)), text, r.model
        except Exception as e:  # network / parse error -> retry
            last = e
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"{model} failed after {retries} attempts: {last}")


def read_jsonl(path):
    p = Path(path)
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def append_jsonl(path, rec, lock=None):
    line = json.dumps(rec, ensure_ascii=False) + "\n"
    if lock:
        with lock:
            open(path, "a").write(line)
    else:
        open(path, "a").write(line)


# ---- fuzzy entity matching shared by agreement and evaluation
from difflib import SequenceMatcher

_STOP = {"of", "and", "or", "with", "to", "in", "for", "due", "on", "by", "possible", "likely", "suspected"}


def _tokens(s):
    return {t for t in norm(s).replace("-", " ").split() if t not in _STOP}


_OPPOSITES = [("hyper", "hypo"), ("left", "right"), ("acute", "chronic"), ("increased", "decreased"),
              ("elevated", "low"), ("high", "low"), ("positive", "negative"), ("normal", "abnormal"),
              ("benign", "malignant"), ("upper", "lower"), ("primary", "secondary"), ("systolic", "diastolic")]


def _conflicting(na, nb):
    if set(re.findall(r"\d+", na)) != set(re.findall(r"\d+", nb)):
        return True
    for x, y in _OPPOSITES:
        if (re.search(rf"\b{x}", na) and re.search(rf"\b{y}", nb) and not re.search(rf"\b{y}", na)) or \
           (re.search(rf"\b{y}", na) and re.search(rf"\b{x}", nb) and not re.search(rf"\b{x}", na)):
            return True
    return False


def text_match(a, b, thr=0.92):
    """Lenient surface match between two concept strings."""
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return False
    if na != nb and _conflicting(na, nb):
        return False
    if na == nb or na.rstrip("s") == nb.rstrip("s"):
        return True
    if SequenceMatcher(None, na, nb).ratio() >= thr:
        return True
    ta, tb = _tokens(a), _tokens(b)
    if ta and tb and (ta <= tb or tb <= ta) and min(len(ta), len(tb)) >= 2:
        return True  # multi-word containment, e.g. "acute kidney injury" vs "prerenal acute kidney injury"
    if len(ta) >= 2 and len(tb) >= 2 and len(ta & tb) / len(ta | tb) >= 0.6:
        return True  # e.g. "normal serum alpha-fetoprotein" vs "normal serum alpha-fetoprotein levels"
    return False


def entities_of(tuples):
    """Unique (type, text) entities of a tuple list; Treatment-* kept as separate types."""
    seen, out = set(), []
    for t in tuples:
        for k, vs in t.items():
            for v in (vs if isinstance(vs, list) else [vs]):
                key = (k, norm(v))
                if norm(v) and key not in seen:
                    seen.add(key)
                    out.append((k, v.strip()))
    return out


def greedy_align(xs, ys, same):
    """One-to-one greedy alignment of two lists under predicate same(x, y). Returns pairs, x_only, y_only."""
    used, pairs = set(), []
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            if j not in used and same(x, y):
                used.add(j)
                pairs.append((i, j))
                break
    xi = {i for i, _ in pairs}
    return pairs, [i for i in range(len(xs)) if i not in xi], [j for j in range(len(ys)) if j not in used]


def _slot_list(t, k):
    v = t.get(k, [])
    return v if isinstance(v, list) else [v]


def _set_match(a, b):
    """Fraction-based overlap of two concept lists under text_match (symmetric Jaccard-like)."""
    if not a and not b:
        return 1.0
    pairs, _, _ = greedy_align(a, b, text_match)
    return len(pairs) / (len(a) + len(b) - len(pairs))


def overlap_coef(a, b):
    """Matched concepts / size of the shorter list (tolerates different list granularity)."""
    if not a or not b:
        return 1.0 if not a and not b else 0.0
    pairs, _, _ = greedy_align(a, b, text_match)
    return len(pairs) / min(len(a), len(b))


def tuple_match(t1, t2, sym_thr=0.5):
    """Same template; Diagnosis and the third slot match; Symptom lists overlap (coefficient) >= sym_thr."""
    if template_of(t1) is None or template_of(t1) != template_of(t2):
        return False
    for k in t1:
        if k == "Symptom":
            if overlap_coef(_slot_list(t1, k), _slot_list(t2, k)) < sym_thr:
                return False
        elif _set_match(_slot_list(t1, k), _slot_list(t2, k)) < 0.5:
            return False
    return True


# ---- relation-level view: decompose tuples into binary relations
RELATION_TYPES = ["Symptom->Diagnosis", "Diagnosis->Complication", "Diagnosis->Treatment-Medication",
                  "Diagnosis->Treatment-Examination", "Diagnosis->Treatment-Other"]


def relations_of(tuples):
    """Unique (relation_type, head, tail) triples; Symptom->Diagnosis plus Diagnosis->third element."""
    seen, out = set(), []
    for t in tuples:
        for d in _slot_list(t, "Diagnosis"):
            pairs = [("Symptom->Diagnosis", s, d) for s in _slot_list(t, "Symptom")]
            pairs += [(f"Diagnosis->{k}", d, v) for k in t if k not in ("Symptom", "Diagnosis") for v in _slot_list(t, k)]
            for r in pairs:
                key = (r[0], norm(r[1]), norm(r[2]))
                if norm(r[1]) and norm(r[2]) and key not in seen:
                    seen.add(key)
                    out.append(r)
    return out


def relation_match(r1, r2):
    return r1[0] == r2[0] and text_match(r1[1], r2[1]) and text_match(r1[2], r2[2])
