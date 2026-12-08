"""Assemble a multi-turn consultation into MedCheck's per-turn reasoning structure.

For turn t the structure contains every element and relation from turns 1..t. Diagnoses, complications
and treatments that the latest turn no longer contains are marked superseded (shown with reduced
opacity); findings are patient facts and stay current. Every node carries an evidence record and the
source-text spans that match it; every edge carries the result of within-tuple checking; conflicts are
computed over the current nodes of each turn.
"""
from concurrent.futures import ThreadPoolExecutor

from . import checks, evidence
from .highlight import find_spans
from .text import same_concept

THIRD = ("Complication", "Treatment-Medication", "Treatment-Examination", "Treatment-Other")


def _values(v):
    return [x for x in (v if isinstance(v, list) else [v]) if x and str(x).strip()]


class Graph:
    def __init__(self):
        self.nodes = []  # {id, type, label, aliases, first_turn}

    def node_id(self, kind, label, turn):
        for n in self.nodes:
            if n["type"] == kind and any(same_concept(label, a) for a in n["aliases"]):
                if label not in n["aliases"]:
                    n["aliases"].append(label)
                return n["id"]
        nid = f"n{len(self.nodes)}"
        self.nodes.append({"id": nid, "type": kind, "label": label.strip(), "aliases": [label], "first_turn": turn})
        return nid


def tuple_edges(graph, tup, turn):
    """Node ids and edges (source, target, kinds) for one reasoning tuple."""
    syms = [graph.node_id("Symptom", s, turn) for s in _values(tup.get("Symptom"))]
    dxs = [graph.node_id("Diagnosis", d, turn) for d in _values(tup.get("Diagnosis"))]
    edges = [(s, d, "Symptom", "Diagnosis") for s in syms for d in dxs]
    for k in THIRD:
        for v in _values(tup.get(k)):
            t = graph.node_id(k, v, turn)
            edges += [(d, t, "Diagnosis", k) for d in dxs]
    return edges


def process(turns, workers=8):
    """turns: [{user, plain_text, reasoning_tuples}] -> structure for the front end."""
    g = Graph()
    per_turn = []
    for t, turn in enumerate(turns):
        es = []
        for tup in turn.get("reasoning_tuples", []):
            es += tuple_edges(g, tup, t)
        per_turn.append(es)

    label = {n["id"]: n for n in g.nodes}
    with ThreadPoolExecutor(workers) as ex:
        ev = dict(zip([n["id"] for n in g.nodes],
                      ex.map(lambda n: evidence.build(n["label"], n["type"]), g.nodes)))
        all_edges = {(a, b): (ka, kb) for es in per_turn for a, b, ka, kb in es}
        checked = dict(zip(all_edges, ex.map(
            lambda e: checks.check_pair(label[e[0]]["label"], all_edges[e][0], label[e[1]]["label"], all_edges[e][1]),
            all_edges)))

    views, seen_nodes, seen_edges = [], {}, {}
    for t, es in enumerate(per_turn):
        latest_nodes = {x for a, b, _, _ in es for x in (a, b)}
        latest_edges = {(a, b) for a, b, _, _ in es}
        for a, b, _, _ in es:
            seen_nodes.setdefault(a, t)
            seen_nodes.setdefault(b, t)
            seen_edges.setdefault((a, b), t)
        nodes = []
        for nid, first in seen_nodes.items():
            n = label[nid]
            current = n["type"] == "Symptom" or nid in latest_nodes or not latest_nodes
            nodes.append({"id": nid, "type": n["type"], "label": n["label"], "current": current,
                          "new": first == t})
        cur_ids = {n["id"] for n in nodes if n["current"]}
        edges = [{"source": a, "target": b, "current": (a, b) in latest_edges or (a in cur_ids and b in cur_ids),
                  **checked[(a, b)]} for (a, b) in seen_edges]
        case_text = " ".join(x["user"] for x in turns[: t + 1])
        conf = checks.conflicts([n for n in nodes if n["current"]], ev, case_text)
        views.append({"turn": t, "nodes": nodes, "edges": edges, "conflicts": conf})

    highlights = {}
    for n in g.nodes:
        spans = []
        for t, turn in enumerate(turns):
            for role, text in (("user", turn["user"]), ("assistant", turn["plain_text"])):
                for alias in n["aliases"]:
                    for a, b in find_spans(alias, text):
                        if not any(s["turn"] == t and s["role"] == role and a < s["end"] and b > s["start"]
                                   for s in spans):
                            spans.append({"turn": t, "role": role, "start": a, "end": b})
        highlights[n["id"]] = spans

    return {"turns": [{"user": x["user"], "assistant": x["plain_text"], "tuples": x.get("reasoning_tuples", [])}
                      for x in turns],
            "nodes": [{k: n[k] for k in ("id", "type", "label", "aliases", "first_turn")} for n in g.nodes],
            "views": views, "evidence": ev, "highlights": highlights}
