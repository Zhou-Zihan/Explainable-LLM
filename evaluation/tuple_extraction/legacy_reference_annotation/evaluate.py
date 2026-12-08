# ARCHIVED: reference-annotation design, superseded by verification-based evaluation. Run from the parent folder with PYTHONPATH=.
"""Step 5: evaluate MedCheck's tuple extraction against the reference, plus run-to-run consistency.

Reference ("gold") variants:
  agreed       - only tuples both LLM annotators agreed on (before human review)
  union        - agreed + every disputed tuple (upper bound on reference size)
  adjudicated  - agreed (minus spot-check rejects) + disputed tuples a human marked 'accept'
                 (available once outputs/human_review.xlsx has decisions)

Metrics:
  entity-level and tuple-level precision / recall / F1, per entity type and per template (run 0)
  consistency: mean pairwise Jaccard over the R runs of each case (entities and tuples; fuzzy and exact)
  error analysis of unmatched system and reference tuples

Usage: python evaluate.py [--review outputs/human_review.xlsx]
Outputs: outputs/metrics.json, outputs/report.md, outputs/error_analysis.csv
"""
import argparse
import csv
import json
import statistics as st
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from common import (ENTITY_TYPES, RELATION_TYPES, TEMPLATES, entities_of, relation_match, relations_of, entity_set, greedy_align,
                    read_jsonl, template_of, text_match, tuple_match, tuple_set,
                    mean_pairwise_jaccard)

OUT = Path(__file__).parent / "outputs"


def prf(tp, n_pred, n_gold):
    p = tp / n_pred if n_pred else float("nan")
    r = tp / n_gold if n_gold else float("nan")
    f = 2 * p * r / (p + r) if n_pred and n_gold and (p + r) else (0.0 if n_pred and n_gold else float("nan"))
    return {"precision": p, "recall": r, "f1": f, "tp": tp, "n_pred": n_pred, "n_gold": n_gold}


def read_decisions(path):
    if not path or not Path(path).exists():
        return None
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True)
    dec = {}
    for name, col_dec, col_corr in (("disputed", 10, 11), ("spot_check", 8, None)):
        ws = wb[name]
        for row in ws.iter_rows(min_row=2, values_only=True):
            rid, d = row[0], (row[col_dec - 1] or "").strip().lower()
            corr = row[col_corr - 1] if col_corr else None
            if rid and d:
                dec[rid] = (d, corr)
    return dec


def build_gold(consensus, mode, decisions):
    gold = {}
    for k, c in consensus.items():
        ts = []
        for g in c["agreed"]:
            if mode == "adjudicated" and decisions.get(g["id"], ("accept",))[0] == "reject":
                continue
            ts.append(g["tuple"])
        for d in c["disputed"]:
            if mode == "union":
                ts.append(d["tuple"])
            elif mode == "adjudicated" and d["id"] in decisions and decisions[d["id"]][0] == "accept":
                corr = decisions[d["id"]][1]
                ts.append(json.loads(corr) if corr else d["tuple"])
        gold[int(k)] = ts
    return gold


def evaluate_extraction(system, gold):
    ent_tp, ent_pred, ent_gold = Counter(), Counter(), Counter()
    tup_tp, tup_pred, tup_gold = Counter(), Counter(), Counter()
    rel_tp, rel_pred, rel_gold = Counter(), Counter(), Counter()
    errors = []
    for k in sorted(gold):
        st_, gt = system[k], gold[k]
        es, eg = entities_of(st_), entities_of(gt)
        pairs, _, _ = greedy_align(es, eg, lambda x, y: x[0] == y[0] and text_match(x[1], y[1]))
        for x, _ in [(es[i], eg[j]) for i, j in pairs]:
            ent_tp[x[0]] += 1
        ent_pred.update(e[0] for e in es)
        ent_gold.update(e[0] for e in eg)

        rs, rg = relations_of(st_), relations_of(gt)
        rpairs, _, _ = greedy_align(rs, rg, relation_match)
        for i, _ in rpairs:
            rel_tp[rs[i][0]] += 1
        rel_pred.update(r[0] for r in rs)
        rel_gold.update(r[0] for r in rg)

        tp_pairs, s_only, g_only = greedy_align(st_, gt, tuple_match)
        for i, _ in tp_pairs:
            tup_tp[template_of(st_[i])] += 1
        tup_pred.update(template_of(t) or "invalid" for t in st_)
        tup_gold.update(template_of(t) for t in gt)

        gold_ents = entities_of(gt)
        for i in s_only:
            t = st_[i]
            if template_of(t) is None:
                kind = "invalid template"
            else:
                ents = entities_of([t])
                found_any = [any(text_match(e[1], g[1]) for g in gold_ents) for e in ents]
                found_typed = [any(e[0] == g[0] and text_match(e[1], g[1]) for g in gold_ents) for e in ents]
                if not all(found_any):
                    kind = "unsupported element (not in reference)"
                elif not all(found_typed):
                    kind = "category error"
                else:
                    kind = "wrong connection"
            errors.append({"case_key": k, "side": "system (precision error)", "error": kind,
                           "template": template_of(t), "tuple": json.dumps(t, ensure_ascii=False)})
        sys_ents = entities_of(st_)
        for j in g_only:
            t = gt[j]
            core = [(kk, v) for kk, vs in t.items() if kk != "Symptom" for v in vs]
            missing = [c for c in core if not any(c[0] == s[0] and text_match(c[1], s[1]) for s in sys_ents)]
            kind = "missed tuple: element absent" if missing else "missed tuple: relation absent"
            errors.append({"case_key": k, "side": "reference (recall error)", "error": kind,
                           "template": template_of(t), "tuple": json.dumps(t, ensure_ascii=False)})

    ent = {t: prf(ent_tp[t], ent_pred[t], ent_gold[t]) for t in ENTITY_TYPES}
    ent["micro"] = prf(sum(ent_tp.values()), sum(ent_pred.values()), sum(ent_gold.values()))
    tup = {t: prf(tup_tp[t], tup_pred[t], tup_gold[t]) for t in TEMPLATES}
    tup["micro"] = prf(sum(tup_tp.values()), sum(tup_pred.values()), sum(tup_gold.values()))
    rel = {t: prf(rel_tp[t], rel_pred[t], rel_gold[t]) for t in RELATION_TYPES}
    rel["micro"] = prf(sum(rel_tp.values()), sum(rel_pred.values()), sum(rel_gold.values()))
    return {"entity": ent, "relation": rel, "tuple": tup}, errors


def fuzzy_jaccard(a, b, same):
    if not a and not b:
        return 1.0
    pairs, _, _ = greedy_align(a, b, same)
    return len(pairs) / (len(a) + len(b) - len(pairs))


def consistency(gens):
    by = defaultdict(list)
    for r in gens:
        by[r["key"]].append(r["reasoning_tuples"])
    ent_f, tup_f, ent_x, tup_x, counts_sd = [], [], [], [], []
    esame = lambda x, y: x[0] == y[0] and text_match(x[1], y[1])
    for k, runs in by.items():
        ents = [entities_of(r) for r in runs]
        ent_f.append(st.mean(fuzzy_jaccard(a, b, esame) for a, b in combinations(ents, 2)))
        tup_f.append(st.mean(fuzzy_jaccard(a, b, tuple_match) for a, b in combinations(runs, 2)))
        ent_x.append(mean_pairwise_jaccard([entity_set(r) for r in runs]))
        tup_x.append(mean_pairwise_jaccard([tuple_set(r) for r in runs]))
        counts_sd.append(st.pstdev(len(r) for r in runs))
    return {"runs_per_case": len(next(iter(by.values()))), "cases": len(by),
            "entity_jaccard_fuzzy": {"mean": st.mean(ent_f), "sd": st.pstdev(ent_f)},
            "tuple_jaccard_fuzzy": {"mean": st.mean(tup_f), "sd": st.pstdev(tup_f)},
            "entity_jaccard_exact": {"mean": st.mean(ent_x), "sd": st.pstdev(ent_x)},
            "tuple_jaccard_exact": {"mean": st.mean(tup_x), "sd": st.pstdev(tup_x)},
            "mean_sd_of_tuple_count": st.mean(counts_sd)}


def f3(x):
    return "–" if x != x else f"{x:.3f}"


def table(block, rows):
    out = ["| | P | R | F1 | TP | #system | #reference |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        m = block[r]
        out.append(f"| {r} | {f3(m['precision'])} | {f3(m['recall'])} | {f3(m['f1'])} | {m['tp']} | {m['n_pred']} | {m['n_gold']} |")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--review", default=str(OUT / "human_review.xlsx"))
    a = ap.parse_args()

    consensus = json.load(open(OUT / "consensus.json"))
    agreement = json.load(open(OUT / "agreement.json"))
    gens = read_jsonl(OUT / "generations.jsonl")
    system = {r["key"]: r["reasoning_tuples"] for r in gens if r["run"] == 0}
    decisions = read_decisions(a.review) or {}
    n_disputed = sum(len(c["disputed"]) for c in consensus.values())
    n_decided = sum(1 for c in consensus.values() for d in c["disputed"] if d["id"] in decisions)
    spot = [decisions[g["id"]][0] for c in consensus.values() for g in c["agreed"]
            if g.get("spot_check") and g["id"] in decisions]

    modes = ["agreed", "union"] + (["adjudicated"] if n_decided else [])
    results, all_errors = {}, {}
    for m in modes:
        results[m], all_errors[m] = evaluate_extraction(system, build_gold(consensus, m, decisions))
    cons = consistency(gens)
    metrics = {"agreement_between_llm_annotators": agreement, "extraction": results, "consistency": cons,
               "human_review": {"disputed_total": n_disputed, "disputed_decided": n_decided,
                                "spot_checked": len(spot), "spot_check_accept_rate":
                                    (spot.count("accept") / len(spot)) if spot else None}}
    json.dump(metrics, open(OUT / "metrics.json", "w"), indent=2)

    primary = "adjudicated" if "adjudicated" in modes else "agreed"
    with open(OUT / "error_analysis.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["case_key", "side", "error", "template", "tuple"])
        w.writeheader()
        w.writerows(all_errors[primary])

    md = [f"# Experiment A – tuple extraction (n = {len(system)} cases, model {gens[0]['model_returned']}, T = {gens[0]['temperature']})", ""]
    md += ["## Agreement between the two LLM annotators",
           f"- Entity category Cohen's κ = {f3(agreement['entity_category_kappa'])} (over {agreement['entities_matched_by_text']} entities found by both)",
           f"- Entity F1 (type-sensitive) = {f3(agreement['entity_f1_type_sensitive'])}",
           f"- Tuple F1 = {f3(agreement['tuple_f1'])} (A {agreement['tuples_A']}, B {agreement['tuples_B']}, agreed {agreement['tuples_agreed']})",
           f"- Human review: {n_decided}/{n_disputed} disputed tuples decided; spot check {len(spot)} items"
           + (f", accept rate {spot.count('accept') / len(spot):.2%}" if spot else ""), ""]
    for m in modes:
        tag = {"agreed": "reference = agreed tuples only (preliminary, before human review)",
               "union": "reference = agreed + all disputed tuples (preliminary upper bound of reference)",
               "adjudicated": "reference = human-adjudicated (final)"}[m]
        md += [f"## Extraction accuracy – {tag}", "", "Entity level", "",
               table(results[m]["entity"], ENTITY_TYPES + ["micro"]), "",
               "Relation level (tuples decomposed into binary relations; robust to template granularity)", "",
               table(results[m]["relation"], RELATION_TYPES + ["micro"]), "",
               "Tuple level (strict: same template, all slots match)", "",
               table(results[m]["tuple"], list(TEMPLATES) + ["micro"]), ""]
    md += ["## Run-to-run consistency", f"{cons['runs_per_case']} runs × {cons['cases']} cases, mean pairwise Jaccard (mean ± SD across cases)", "",
           "| | fuzzy match | exact (normalised string) |", "|---|---|---|",
           f"| entities | {cons['entity_jaccard_fuzzy']['mean']:.3f} ± {cons['entity_jaccard_fuzzy']['sd']:.3f} | {cons['entity_jaccard_exact']['mean']:.3f} ± {cons['entity_jaccard_exact']['sd']:.3f} |",
           f"| tuples | {cons['tuple_jaccard_fuzzy']['mean']:.3f} ± {cons['tuple_jaccard_fuzzy']['sd']:.3f} | {cons['tuple_jaccard_exact']['mean']:.3f} ± {cons['tuple_jaccard_exact']['sd']:.3f} |", "",
           f"## Error analysis (reference = {primary})", "", "| side | error | count |", "|---|---|---|"]
    for (side, err), n in sorted(Counter((e["side"], e["error"]) for e in all_errors[primary]).items()):
        md.append(f"| {side} | {err} | {n} |")
    (OUT / "report.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
