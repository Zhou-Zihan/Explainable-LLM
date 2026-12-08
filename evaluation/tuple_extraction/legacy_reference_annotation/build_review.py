# ARCHIVED: reference-annotation design, superseded by verification-based evaluation. Run from the parent folder with PYTHONPATH=.
"""Step 4: inter-annotator agreement, consensus reference, and the human review workbook.

- Agreement between annotator A and B (the two LLMs):
    * entity category agreement: Cohen's kappa over entities both annotators extracted (matched by text)
    * entity F1 (type-sensitive) and tuple F1 between A and B
- Consensus: tuples on which A and B agree are accepted automatically.
  Tuples produced by only one annotator go to human review.
  A random 20% of agreed tuples are flagged for a human spot check.

Usage: python build_review.py [--spot 0.2 --seed 2026]
Outputs: outputs/consensus.json, outputs/agreement.json, outputs/human_review.xlsx
"""
import argparse
import json
import random
from collections import Counter
from pathlib import Path

from common import (ENTITY_TYPES, TEMPLATES, entities_of, greedy_align, read_jsonl,
                    template_of, text_match, tuple_match)

OUT = Path(__file__).parent / "outputs"


def cohen_kappa(pairs, labels):
    n = len(pairs)
    if n == 0:
        return float("nan")
    po = sum(a == b for a, b in pairs) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(ca[l] * cb[l] for l in labels) / (n * n)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def align_entities(ea, eb):
    """Returns (same-type pairs, type-conflict pairs, a_only, b_only) over (type, text) lists."""
    p1, ra, rb = greedy_align(ea, eb, lambda x, y: x[0] == y[0] and text_match(x[1], y[1]))
    ea2, eb2 = [ea[i] for i in ra], [eb[j] for j in rb]
    p2, ra2, rb2 = greedy_align(ea2, eb2, lambda x, y: text_match(x[1], y[1]))
    same = [(ea[i], eb[j]) for i, j in p1]
    conflict = [(ea2[i], eb2[j]) for i, j in p2]
    return same, conflict, [ea2[i] for i in ra2], [eb2[j] for j in rb2]


def fmt_slot(t, k):
    return ", ".join(t.get(k, []))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spot", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args()

    ann = read_jsonl(OUT / "annotations.jsonl")
    gens = {r["key"]: r for r in read_jsonl(OUT / "generations.jsonl") if r["run"] == 0}
    by = {(r["key"], r["annotator"]): r["tuples"] for r in ann}
    keys = sorted(gens)

    cat_pairs, n_same, n_conf, n_ea, n_eb = [], 0, 0, 0, 0
    n_ta = n_tb = n_tm = 0
    consensus, review = {}, []
    for k in keys:
        ta, tb = by[(k, "A")], by[(k, "B")]
        ea, eb = entities_of(ta), entities_of(tb)
        same, conf, _, _ = align_entities(ea, eb)
        cat_pairs += [(x[0], y[0]) for x, y in same + conf]
        n_same, n_conf, n_ea, n_eb = n_same + len(same), n_conf + len(conf), n_ea + len(ea), n_eb + len(eb)

        pairs, a_only, b_only = greedy_align(ta, tb, tuple_match)
        n_ta, n_tb, n_tm = n_ta + len(ta), n_tb + len(tb), n_tm + len(pairs)
        consensus[k] = {"agreed": [{"id": f"{k}-AG{n}", "tuple": ta[i], "alt_B": tb[j]} for n, (i, j) in enumerate(pairs)],
                        "disputed": []}
        for src, idxs, tl, other in (("A", a_only, ta, tb), ("B", b_only, tb, ta)):
            for i in idxs:
                t = tl[i]
                rid = f"{k}-{src}{i}"
                consensus[k]["disputed"].append({"id": rid, "source": src, "tuple": t})
                # closest tuple from the other annotator with the same diagnosis, as a hint
                hint = next((o for o in other if any(text_match(d, e) for d in o.get("Diagnosis", [])
                                                     for e in t.get("Diagnosis", []))), None)
                review.append({"review_id": rid, "case_key": k, "only_in": f"annotator {src}",
                               "template": template_of(t), "t": t,
                               "hint": "" if hint is None else json.dumps(hint, ensure_ascii=False)})

    agreement = {
        "entity_category_kappa": cohen_kappa(cat_pairs, ENTITY_TYPES),
        "entities_matched_by_text": len(cat_pairs), "entity_type_conflicts": n_conf,
        "entity_f1_type_sensitive": 2 * n_same / (n_ea + n_eb) if n_ea + n_eb else float("nan"),
        "tuple_f1": 2 * n_tm / (n_ta + n_tb) if n_ta + n_tb else float("nan"),
        "tuples_A": n_ta, "tuples_B": n_tb, "tuples_agreed": n_tm,
        "tuples_to_review": len(review),
    }
    json.dump(agreement, open(OUT / "agreement.json", "w"), indent=2)

    rng = random.Random(a.seed)
    agreed_all = [g for k in keys for g in consensus[k]["agreed"]]
    spot_ids = {g["id"] for g in rng.sample(agreed_all, round(a.spot * len(agreed_all)))}
    for g in agreed_all:
        g["spot_check"] = g["id"] in spot_ids
    json.dump({str(k): v for k, v in consensus.items()}, open(OUT / "consensus.json", "w"), indent=2, ensure_ascii=False)

    write_workbook(review, [g for g in agreed_all if g["spot_check"]], gens, keys)
    print(json.dumps(agreement, indent=2))
    print(f"spot-check items: {len(spot_ids)}  -> outputs/human_review.xlsx")


def write_workbook(review, spot, gens, keys):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    ws = wb.active
    ws.title = "README"
    lines = [
        "MedCheck Experiment A - human review of reference tuples",
        "",
        "Two LLM annotators (A: Claude Opus 5.5, B: GPT-5.5) independently wrote the reasoning tuples that each",
        "MedCheck response asserts. Tuples on which both agreed were accepted automatically.",
        "",
        "Sheet 'disputed': tuples written by only one annotator. For each row, read the response (sheet 'responses')",
        "and set 'decision' to:",
        "   accept  - the response really asserts this reasoning (as written, or close enough)",
        "   reject  - the response does not assert it, or it duplicates another accepted row of the same case",
        "Optional: put a corrected tuple in 'corrected_json' (same format as the 'hint' column) and note why.",
        "",
        "Sheet 'spot_check': a random 20% of the automatically accepted tuples. Set 'decision' to accept or reject",
        "in the same way. This estimates how reliable the automatic agreement is.",
        "",
        "Rule of thumb: judge only whether the RESPONSE states the relation, not whether it is medically correct.",
        "Templates: " + "; ".join(f"{k}=({', '.join(v)})" for k, v in TEMPLATES.items()),
    ]
    for i, l in enumerate(lines, 1):
        ws.cell(i, 1, l)
    ws["A1"].font = Font(bold=True, size=13)
    ws.column_dimensions["A"].width = 120

    third = ["Complication", "Treatment-Medication", "Treatment-Examination", "Treatment-Other"]
    head = ["review_id", "case_key", "only_in", "template", "Symptom", "Diagnosis", "Third element type",
            "Third element", "hint (other annotator, same diagnosis)", "decision", "corrected_json", "note"]

    def fill(sheet, rows, first_cols):
        sheet.append(head if first_cols == "disputed" else
                     ["review_id", "case_key", "template", "Symptom", "Diagnosis", "Third element type",
                      "Third element", "decision", "note"])
        for c in sheet[1]:
            c.font = Font(bold=True)
            c.fill = PatternFill("solid", fgColor="DDEBF7")
        dv = DataValidation(type="list", formula1='"accept,reject"', allow_blank=True)
        sheet.add_data_validation(dv)
        for r in rows:
            t = r["t"] if "t" in r else r["tuple"]
            tk = next((k for k in third if k in t), "")
            if first_cols == "disputed":
                sheet.append([r["review_id"], r["case_key"], r["only_in"], r["template"], fmt_slot(t, "Symptom"),
                              fmt_slot(t, "Diagnosis"), tk, fmt_slot(t, tk), r["hint"], "", "", ""])
                dv.add(f"J{sheet.max_row}")
            else:
                sheet.append([r["id"], int(r["id"].split("-")[0]), template_of(t), fmt_slot(t, "Symptom"),
                              fmt_slot(t, "Diagnosis"), tk, fmt_slot(t, tk), "", ""])
                dv.add(f"H{sheet.max_row}")
        for col, w in zip("ABCDEFGHIJKL", [12, 9, 12, 9, 45, 30, 20, 30, 50, 10, 30, 30]):
            sheet.column_dimensions[col].width = w
        for row in sheet.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        sheet.freeze_panes = "A2"

    fill(wb.create_sheet("disputed"), review, "disputed")
    fill(wb.create_sheet("spot_check"), spot, "spot")

    wr = wb.create_sheet("responses")
    wr.append(["case_key", "case (input to MedCheck)", "MedCheck response text"])
    for c in wr[1]:
        c.font = Font(bold=True)
    for k in keys:
        wr.append([k, gens[k]["user_message"], gens[k]["plain_text"]])
    wr.column_dimensions["A"].width = 9
    wr.column_dimensions["B"].width = 70
    wr.column_dimensions["C"].width = 90
    for row in wr.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(OUT / "human_review.xlsx")


if __name__ == "__main__":
    main()
