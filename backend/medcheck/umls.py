"""UMLS UTS REST client (search, definitions, relations), cached."""
import requests

from .cache import cached
from .config import UMLS_API_KEY
from .text import concept_query, norm, tokens

BASE = "https://uts-ws.nlm.nih.gov/rest"
DEF_PRIORITY = ["MSH", "NCI", "MEDLINEPLUS", "HPO", "CSP", "NCI_NCI-GLOSS", "MDR", "SNOMEDCT_US"]


def _get(path, **params):
    params["apiKey"] = UMLS_API_KEY
    r = requests.get(BASE + path, params=params, timeout=30)
    if r.status_code in (400, 404):
        return {}
    if r.status_code != 200:  # do not raise with the URL, which contains the API key
        raise RuntimeError(f"UMLS request {path} failed with HTTP {r.status_code}")
    return r.json()


def _stem(w):
    for suf in ("ing", "es", "ed", "s", "al"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def _stems(s):
    return {_stem(t) for t in tokens(s)}


def _compatible(phrase, name):
    """Keep a hit when all words of the phrase appear in the concept name (which may add at most two
    words), or all words of the name appear in the phrase."""
    a, b = _stems(phrase), _stems(name)
    return bool(a and b and ((a <= b and len(b) <= len(a) + 2) or b <= a))


_BREAK = {"of", "with", "due", "secondary", "from", "in", "on", "after", "and", "or", "to", "for", "by", "without"}
_STOPWORDS = _BREAK | {"the", "a", "an", "use"}


def _phrases(q):
    """The query; then suffixes that keep the head noun (the last word), e.g. 'albuterol', 'nasal mucosa';
    then the chunk before a preposition or a verb, e.g. 'viral upper respiratory infection'."""
    words = q.split()
    n = len(words)
    yield q
    seen = {q}
    for i in range(1, n):
        span = words[i:]
        if span[0] in _STOPWORDS:
            continue
        p = " ".join(span)
        if p not in seen and tokens(p):
            seen.add(p)
            yield p
    for j in range(1, n):
        if words[j] in _BREAK or words[j].endswith("ing"):
            p = " ".join(words[:j])
            if p not in seen and tokens(p) and words[j - 1] not in _STOPWORDS:
                seen.add(p)
                yield p


def candidates(term, kind="", k=3):
    """Up to k validated concepts for a term, most specific first: [{cui, name, matched_phrase}]."""
    q = concept_query(term, kind)

    def compute():
        out, seen = [], set()
        for p in _phrases(q):
            for st in ("exact", "normalizedWords", "words"):
                res = _get("/search/current", string=p, searchType=st, pageSize=10).get("result", {}).get("results", [])
                ok = [x for x in res if x.get("ui") and x["ui"] != "NONE" and _compatible(p, x["name"])]
                # prefer a concept whose name equals the phrase (e.g. 'Corticosteroids' over 'Corticosteroid otologicals')
                hit = next((x for x in ok if norm(x["name"]).rstrip("s") == norm(p).rstrip("s")), ok[0] if ok else None)
                if hit:
                    if hit["ui"] not in seen:
                        seen.add(hit["ui"])
                        out.append({"cui": hit["ui"], "name": hit["name"], "matched_phrase": p, "search_type": st})
                    break
            if len(out) >= k:
                break
        return {"hits": out}

    return cached("umls.candidates.v3", [q, k], compute)["hits"]


def search(term, kind=""):
    """Best validated concept {cui, name, ...} for a term, or None."""
    c = candidates(term, kind)
    return c[0] if c else None


def definition(cui):
    def compute():
        res = _get(f"/content/current/CUI/{cui}/definitions", pageSize=50).get("result", []) or []
        by_src = {d.get("rootSource"): d.get("value") for d in res}
        for src in DEF_PRIORITY:
            if by_src.get(src):
                return {"text": by_src[src], "source": src}
        return {"text": res[0]["value"], "source": res[0].get("rootSource")} if res else {"text": "", "source": None}

    return cached("umls.definition", cui, compute)


def relations(cui, labels):
    """Relations of a concept restricted to the given additional relation labels: [{label, name}]."""
    labels = sorted(set(labels))

    def compute():
        out, page = [], 1
        while True:
            js = _get(f"/content/current/CUI/{cui}/relations", includeAdditionalRelationLabels=",".join(labels),
                      pageSize=500, pageNumber=page)
            for x in js.get("result", []) or []:
                out.append({"label": x.get("additionalRelationLabel") or x.get("relationLabel"),
                            "name": x.get("relatedIdName")})
            if page >= int(js.get("pageCount") or 1) or page >= 5:
                break
            page += 1
        seen, uniq = set(), []
        for r in out:
            k = (r["label"], norm(r["name"]))
            if k not in seen:
                seen.add(k)
                uniq.append(r)
        return uniq

    return cached("umls.relations", [cui, labels], compute)
