"""Step 5: final metrics for Experiment A (verification-based).

Each judgment item takes the judges' shared value; disputed items take the human decision
from outputs/human_review.xlsx. While some disputed items are undecided, metrics are reported
as a range: undecided items resolved in the system's favour (upper) and against it (lower).

Metrics
  accuracy     tuple accuracy = all elements supported + categories correct + relation asserted
               (overall and per template); element support and category accuracy per category
  completeness coverage checklist (covered = 1, partial = 0.5, over applicable responses)
  consistency  mean pairwise Jaccard over the runs of each case (entities and tuples; fuzzy and exact)
  errors       counts of error types, plus the omissions the judges listed

Usage: python evaluate.py [--runs 0 --review outputs/human_review.xlsx]
Outputs: outputs/metrics.json, outputs/report.md, outputs/tuple_verdicts.csv, outputs/omissions.csv
"""
import argparse
import csv
import json
import statistics as st
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from build_review import judgment_items, load
from common import (ENTITY_TYPES, TEMPLATES, entities_of, entity_set, greedy_align, mean_pairwise_jaccard,
                    read_jsonl, template_of, text_match, tuple_match, tuple_set)
from verify import COVERAGE_ITEMS, JUDGES, element_ids

OUT = Path(__file__).parent / "outputs"
COV_SCORE = {"covered": 1.0, "partial": 0.5, "not_covered": 0.0}


def read_review(path):
    dec, spot = {}, {}
    if not Path(path).exists():
        return dec, spot
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True)
    for row in wb["disputed"].iter_rows(min_row=2, values_only=True):
        if row[0] and row[9] is not None and str(row[9]).strip():
            v = str(row[9]).strip()
            dec[row[0]] = {"TRUE": True, "FALSE": False}.get(v.upper(), v)
    for row in wb["spot_check"].iter_rows(min_row=2, values_only=True):
        if row[0] and row[7]:
            spot[row[0]] = (str(row[7]).strip().lower(), row[5])
    return dec, spot


def resolve(items, decisions, favour):
    """item_id -> final value. favour=True resolves undecided items in the system's favour."""
    out, undecided = {}, 0
    for i in items:
        if i["A"] == i["B"]:
            out[i["item_id"]] = i["A"]
        elif i["item_id"] in decisions:
            out[i["item_id"]] = decisions[i["item_id"]]
        else:
            undecided += 1
            if i["kind"] == "coverage":
                order = ["covered", "partial", "not_covered", "not_applicable"]
                vals = sorted([i["A"], i["B"]], key=order.index)
                out[i["item_id"]] = vals[0] if favour else vals[-1]
            else:
                out[i["item_id"]] = favour
    return out, undecided


def score(gens, resp, final):
    verdicts = []
    el = defaultdict(lambda: Counter())
    for (k, run) in resp:
        tuples = gens[(k, run)]["reasoning_tuples"]
        for n, t in enumerate(tuples, 1):
            tid = str(n)
            els = [(eid, slot, text) for ti, eid, slot, text in element_ids(tuples) if ti == tid]
            unsup = [f"{text} [{slot}]" for eid, slot, text in els if not final[f"{k}|{run}|{eid}|supported"]]
            wrongcat = [f"{text} [{slot}]" for eid, slot, text in els if not final[f"{k}|{run}|{eid}|category_correct"]]
            link = final[f"{k}|{run}|{tid}|link_asserted"]
            for eid, slot, text in els:
                el[slot]["n"] += 1
                el[slot]["supported"] += final[f"{k}|{run}|{eid}|supported"]
                el[slot]["category_correct"] += final[f"{k}|{run}|{eid}|category_correct"]
            errs = (["element not in response"] if unsup else []) + (["category error"] if wrongcat else []) + \
                   ([] if link else ["relation not asserted"]) + ([] if template_of(t) else ["invalid template"])
            verdicts.append({"key": k, "run": run, "tuple_id": tid, "template": template_of(t) or "invalid",
                             "tuple": json.dumps(t, ensure_ascii=False), "correct": not errs,
                             "errors": "; ".join(errs), "unsupported": "; ".join(unsup),
                             "wrong_category": "; ".join(wrongcat)})
    n = len(verdicts)
    acc = {"tuple_accuracy": sum(v["correct"] for v in verdicts) / n, "n_tuples": n,
           "by_template": {tp: {"n": c, "accuracy": sum(v["correct"] for v in verdicts if v["template"] == tp) / c}
                           for tp, c in sorted(Counter(v["template"] for v in verdicts).items())},
           "elements": {s: {"n": el[s]["n"], "supported": el[s]["supported"] / el[s]["n"],
                            "category_correct": el[s]["category_correct"] / el[s]["n"]}
                        for s in ENTITY_TYPES if el[s]["n"]},
           "error_counts": dict(Counter(e for v in verdicts for e in v["errors"].split("; ") if e))}
    tot = Counter()
    for s in el:
        tot.update(el[s])
    acc["elements"]["all"] = {"n": tot["n"], "supported": tot["supported"] / tot["n"],
                              "category_correct": tot["category_correct"] / tot["n"]}
    cov = {}
    for c in COVERAGE_ITEMS:
        vals = [final[f"{k}|{run}|coverage|{c}"] for (k, run) in resp]
        app = [COV_SCORE[v] for v in vals if v in COV_SCORE]
        cov[c] = {"distribution": dict(Counter(vals)), "n_applicable": len(app),
                  "score": sum(app) / len(app) if app else float("nan"),
                  "fully_covered": sum(v == 1.0 for v in app) / len(app) if app else float("nan")}
    return acc, cov, verdicts


def fuzzy_jaccard(a, b, same):
    if not a and not b:
        return 1.0
    pairs, _, _ = greedy_align(a, b, same)
    return len(pairs) / (len(a) + len(b) - len(pairs))


def consistency():
    by = defaultdict(list)
    for r in read_jsonl(OUT / "generations.jsonl"):
        by[r["key"]].append(r["reasoning_tuples"])
    esame = lambda x, y: x[0] == y[0] and text_match(x[1], y[1])
    m = {"ef": [], "tf": [], "ex": [], "tx": [], "sd": []}
    for runs in by.values():
        ents = [entities_of(r) for r in runs]
        m["ef"].append(st.mean(fuzzy_jaccard(a, b, esame) for a, b in combinations(ents, 2)))
        m["tf"].append(st.mean(fuzzy_jaccard(a, b, tuple_match) for a, b in combinations(runs, 2)))
        m["ex"].append(mean_pairwise_jaccard([entity_set(r) for r in runs]))
        m["tx"].append(mean_pairwise_jaccard([tuple_set(r) for r in runs]))
        m["sd"].append(st.pstdev(len(r) for r in runs))
    ms = lambda xs: {"mean": st.mean(xs), "sd": st.pstdev(xs)}
    return {"runs_per_case": len(next(iter(by.values()))), "cases": len(by),
            "entity_jaccard_fuzzy": ms(m["ef"]), "tuple_jaccard_fuzzy": ms(m["tf"]),
            "entity_jaccard_exact": ms(m["ex"]), "tuple_jaccard_exact": ms(m["tx"]),
            "mean_sd_of_tuple_count": st.mean(m["sd"])}


def rng(lo, hi, pct=True):
    f = (lambda x: f"{100 * x:.1f}%") if pct else (lambda x: f"{x:.3f}")
    return f(lo) if abs(lo - hi) < 1e-9 else f"{f(lo)} – {f(hi)}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="0")
    ap.add_argument("--review", default=str(OUT / "human_review.xlsx"))
    a = ap.parse_args()
    runs = {int(x) for x in a.runs.split(",")}
    gens, ver, resp = load(runs)
    items = list(judgment_items(gens, ver, resp))
    decisions, spot = read_review(a.review)
    agreement = json.load(open(OUT / "judge_agreement.json"))

    final_lo, undecided = resolve(items, decisions, favour=False)
    final_hi, _ = resolve(items, decisions, favour=True)
    acc_lo, cov_lo, verdicts = score(gens, resp, final_lo)
    acc_hi, cov_hi, _ = score(gens, resp, final_hi)
    cons = consistency()
    spot_agree = [v == verdict for v, verdict in spot.values()]
    metrics = {"responses": len(resp), "generator": gens[resp[0]]["model_returned"],
               "temperature": gens[resp[0]]["temperature"], "judges": JUDGES, "judge_agreement": agreement,
               "human_review": {"disputed": agreement["disputed_items"], "undecided": undecided,
                                "spot_checked": len(spot),
                                "spot_check_agreement_with_judges": (sum(spot_agree) / len(spot_agree)) if spot_agree else None},
               "accuracy": {"lower": acc_lo, "upper": acc_hi}, "completeness": {"lower": cov_lo, "upper": cov_hi},
               "consistency": cons}
    json.dump(metrics, open(OUT / "metrics.json", "w"), indent=2)

    with open(OUT / "tuple_verdicts.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(verdicts[0]))
        w.writeheader()
        w.writerows(verdicts)
    with open(OUT / "omissions.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["case_key", "run", "judge", "omitted reasoning step"])
        for (k, run) in resp:
            for j in JUDGES:
                for o in ver[(k, run, j)].get("omitted", []):
                    w.writerow([k, run, j, o])

    status = ("final (all disputed items decided by a human)" if undecided == 0 else
              f"PRELIMINARY: {undecided} of {agreement['disputed_items']} disputed items undecided; "
              "ranges show undecided items resolved against / in favour of the system")
    md = [f"# Experiment A – tuple extraction, verification-based ({len(resp)} responses, "
          f"{metrics['generator']}, T = {metrics['temperature']})", "", f"Status: {status}", "",
          f"Judges: A = {JUDGES['A']}, B = {JUDGES['B']}", "",
          "## Agreement between the two judges", "", "| item | n | % agreement | Cohen's κ | Gwet's AC1 |", "|---|---|---|---|---|"]
    for k, v in agreement.items():
        if isinstance(v, dict) and "n" in v:
            md.append(f"| {k} | {v['n']} | {100 * v['percent_agreement']:.1f}% | {v['cohen_kappa']:.3f} | {v['gwet_ac1']:.3f} |")
    md += ["", f"Disputed items sent to human review: {agreement['disputed_items']}; spot-check tuples: "
           f"{agreement['spot_check']} (checked so far: {len(spot)}"
           + (f", agreement with judges {100 * sum(spot_agree) / len(spot_agree):.1f}%" if spot_agree else "") + ")", "",
           "## Accuracy", "", f"Tuple accuracy: **{rng(acc_lo['tuple_accuracy'], acc_hi['tuple_accuracy'])}** "
           f"(n = {acc_lo['n_tuples']} tuples)", "", "| template | n | tuple accuracy |", "|---|---|---|"]
    for tp in acc_lo["by_template"]:
        md.append(f"| {tp} {TEMPLATES.get(tp, '')} | {acc_lo['by_template'][tp]['n']} | "
                  f"{rng(acc_lo['by_template'][tp]['accuracy'], acc_hi['by_template'][tp]['accuracy'])} |")
    md += ["", "| element category | n | supported by response | category correct |", "|---|---|---|---|"]
    for s in list(acc_lo["elements"]):
        lo, hi = acc_lo["elements"][s], acc_hi["elements"][s]
        md.append(f"| {s} | {lo['n']} | {rng(lo['supported'], hi['supported'])} | "
                  f"{rng(lo['category_correct'], hi['category_correct'])} |")
    md += ["", "Errors (a tuple can have several):", ""] + \
          [f"- {e}: {n}" for e, n in sorted(acc_lo["error_counts"].items(), key=lambda x: -x[1])]
    md += ["", "## Completeness (coverage of the response by the tuple set)", "",
           "| item | applicable | score (covered=1, partial=0.5) | fully covered | distribution |", "|---|---|---|---|---|"]
    for c in COVERAGE_ITEMS:
        lo, hi = cov_lo[c], cov_hi[c]
        md.append(f"| {c} | {lo['n_applicable']} | {rng(lo['score'], hi['score'])} | "
                  f"{rng(lo['fully_covered'], hi['fully_covered'])} | {lo['distribution']} |")
    md += ["", "## Run-to-run consistency", "",
           f"{cons['runs_per_case']} runs × {cons['cases']} cases, mean pairwise Jaccard (mean ± SD across cases)", "",
           "| | fuzzy match | exact (normalised string) |", "|---|---|---|",
           f"| entities | {cons['entity_jaccard_fuzzy']['mean']:.3f} ± {cons['entity_jaccard_fuzzy']['sd']:.3f} | "
           f"{cons['entity_jaccard_exact']['mean']:.3f} ± {cons['entity_jaccard_exact']['sd']:.3f} |",
           f"| tuples | {cons['tuple_jaccard_fuzzy']['mean']:.3f} ± {cons['tuple_jaccard_fuzzy']['sd']:.3f} | "
           f"{cons['tuple_jaccard_exact']['mean']:.3f} ± {cons['tuple_jaccard_exact']['sd']:.3f} |",
           f"", f"Mean SD of the number of tuples per response across runs: {cons['mean_sd_of_tuple_count']:.2f}"]
    (OUT / "report.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
