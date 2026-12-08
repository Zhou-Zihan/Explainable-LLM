"""Step 4: judge agreement and the human review workbook.

Every judgment item (element support, element category, tuple link, coverage item) on which
the two judges disagree goes to the 'disputed' sheet. A random 20% of tuples on which the
judges agree in every item go to the 'spot_check' sheet, to estimate how reliable the
automatic agreement is.

Usage: python build_review.py [--runs 0 --spot 0.2 --seed 2026]
Outputs: outputs/judge_agreement.json, outputs/human_review.xlsx
"""
import argparse
import json
import random
from collections import Counter
from pathlib import Path

from common import read_jsonl, template_of
from verify import COVERAGE_ITEMS, JUDGES, element_ids

OUT = Path(__file__).parent / "outputs"
COVERAGE_VALUES = ["covered", "partial", "not_covered", "not_applicable"]


def cohen_kappa(pairs):
    n = len(pairs)
    if n == 0:
        return float("nan")
    labels = {x for p in pairs for x in p}
    po = sum(a == b for a, b in pairs) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(ca[l] * cb[l] for l in labels) / (n * n)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def gwet_ac1(pairs, categories):
    """Gwet's AC1: chance-corrected agreement that stays stable when one category dominates."""
    n = len(pairs)
    if n == 0:
        return float("nan")
    po = sum(a == b for a, b in pairs) / n
    q = len(categories)
    pe = sum(((sum(a == c for a, _ in pairs) + sum(b == c for _, b in pairs)) / (2 * n)) *
             (1 - (sum(a == c for a, _ in pairs) + sum(b == c for _, b in pairs)) / (2 * n)) for c in categories) / (q - 1)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def load(runs):
    gens = {(r["key"], r["run"]): r for r in read_jsonl(OUT / "generations.jsonl") if r["run"] in runs}
    ver = {(r["key"], r["run"], r["judge"]): r for r in read_jsonl(OUT / "verifications.jsonl") if r["run"] in runs}
    resp = sorted(k for k in gens if (k[0], k[1], "A") in ver and (k[0], k[1], "B") in ver)
    return gens, ver, resp


def judgment_items(gens, ver, resp):
    """Yield dicts: item_id, response id, kind, field, A value, B value, context."""
    for (k, run) in resp:
        g, A, B = gens[(k, run)], ver[(k, run, "A")], ver[(k, run, "B")]
        tuples = g["reasoning_tuples"]
        for tid, eid, slot, text in element_ids(tuples):
            for field in ("supported", "category_correct"):
                yield {"item_id": f"{k}|{run}|{eid}|{field}", "key": k, "run": run, "kind": "element",
                       "tuple_id": tid, "element_id": eid, "slot": slot, "text": text, "field": field,
                       "A": bool(A["elements"][eid][field]), "B": bool(B["elements"][eid][field]),
                       "tuple": tuples[int(tid) - 1]}
        for i, t in enumerate(tuples, 1):
            tid = str(i)
            yield {"item_id": f"{k}|{run}|{tid}|link_asserted", "key": k, "run": run, "kind": "tuple",
                   "tuple_id": tid, "field": "link_asserted", "A": bool(A["tuples"][tid]["link_asserted"]),
                   "B": bool(B["tuples"][tid]["link_asserted"]), "tuple": t}
        for c in COVERAGE_ITEMS:
            yield {"item_id": f"{k}|{run}|coverage|{c}", "key": k, "run": run, "kind": "coverage", "field": c,
                   "A": A["coverage"][c], "B": B["coverage"][c]}


def tuple_text(t):
    return " | ".join(f"{k}: {', '.join(v)}" for k, v in t.items())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="0")
    ap.add_argument("--spot", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args()
    runs = {int(x) for x in a.runs.split(",")}
    gens, ver, resp = load(runs)
    items = list(judgment_items(gens, ver, resp))

    agreement = {"judges": JUDGES, "responses": len(resp)}
    for kind, field in [("element", "supported"), ("element", "category_correct"), ("tuple", "link_asserted")] + \
                       [("coverage", c) for c in COVERAGE_ITEMS]:
        pairs = [(i["A"], i["B"]) for i in items if i["kind"] == kind and i["field"] == field]
        agreement[f"{kind}.{field}"] = {"n": len(pairs), "percent_agreement": sum(x == y for x, y in pairs) / len(pairs),
                                        "cohen_kappa": cohen_kappa(pairs),
                                        "gwet_ac1": gwet_ac1(pairs, COVERAGE_VALUES if kind == "coverage" else [True, False])}
    disputed = [i for i in items if i["A"] != i["B"]]
    agreement["disputed_items"] = len(disputed)

    # tuples where both judges agree on every element and link item
    tuple_has_dispute = {(i["key"], i["run"], i["tuple_id"]) for i in disputed if i["kind"] != "coverage"}
    all_tuples = [(k, run, str(n)) for (k, run) in resp for n in range(1, len(gens[(k, run)]["reasoning_tuples"]) + 1)]
    agreed_tuples = [t for t in all_tuples if t not in tuple_has_dispute]
    spot = sorted(random.Random(a.seed).sample(agreed_tuples, round(a.spot * len(agreed_tuples))))
    agreement["tuples_total"], agreement["tuples_fully_agreed"], agreement["spot_check"] = \
        len(all_tuples), len(agreed_tuples), len(spot)
    json.dump(agreement, open(OUT / "judge_agreement.json", "w"), indent=2)

    # consensus verdict for each spot-check tuple (all items agreed, so take judge A)
    spot_rows = []
    for (k, run, tid) in spot:
        A, t = ver[(k, run, "A")], gens[(k, run)]["reasoning_tuples"][int(tid) - 1]
        els = [(eid, slot, text) for ti, eid, slot, text in element_ids(gens[(k, run)]["reasoning_tuples"]) if ti == tid]
        problems = [f"{text} [{slot}] not supported" for eid, slot, text in els if not A["elements"][eid]["supported"]]
        problems += [f"{text} [{slot}] wrong category" for eid, slot, text in els if not A["elements"][eid]["category_correct"]]
        if not A["tuples"][tid]["link_asserted"]:
            problems.append("relation not asserted by the response")
        spot_rows.append({"spot_id": f"{k}|{run}|{tid}", "key": k, "run": run, "template": template_of(t),
                          "tuple": tuple_text(t), "verdict": "correct" if not problems else "incorrect",
                          "problems": "; ".join(problems)})

    write_workbook(disputed, spot_rows, gens, resp)
    print(json.dumps(agreement, indent=2))


def write_workbook(disputed, spot_rows, gens, resp):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    ws = wb.active
    ws.title = "README"
    lines = [
        "MedCheck Experiment A – human review of disputed verification judgments",
        "",
        f"Two LLM judges (A: {JUDGES['A']}, B: {JUDGES['B']}) checked every reasoning tuple MedCheck extracted",
        "against the response text. Where they agree, their judgment is used. Please decide the items below.",
        "Judge faithfulness to the RESPONSE (sheet 'responses'), not whether the medicine is correct.",
        "",
        "Sheet 'disputed' – one row per judgment on which the judges differ. Fill 'decision':",
        "  supported         TRUE if the element is stated/implied in the response (findings: or in the case and used by the response)",
        "  category_correct  TRUE if the element belongs to its slot's category (Symptom / Diagnosis / Complication /",
        "                    Treatment-Medication / Treatment-Examination / Treatment-Other)",
        "  link_asserted     TRUE if the response connects these elements in this way",
        "  coverage items    covered / partial / not_covered / not_applicable: how well the whole tuple set captures that",
        "                    part of the response (main diagnosis, final answer, management, complications, key findings)",
        "",
        "Sheet 'spot_check' – random 20% of tuples on which both judges agreed in every item. Read the tuple and the",
        "response, then fill 'human_verdict' with correct / incorrect (correct = all elements supported, categories right,",
        "and the response asserts the relation). This estimates how reliable the automatic judgments are.",
    ]
    for i, l in enumerate(lines, 1):
        ws.cell(i, 1, l)
    ws["A1"].font = Font(bold=True, size=13)
    ws.column_dimensions["A"].width = 130

    def style(sheet, widths):
        for c in sheet[1]:
            c.font = Font(bold=True)
            c.fill = PatternFill("solid", fgColor="DDEBF7")
        for col, w in widths.items():
            sheet.column_dimensions[col].width = w
        for row in sheet.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        sheet.freeze_panes = "A2"

    wd = wb.create_sheet("disputed")
    wd.append(["item_id", "case_key", "run", "question", "element", "element slot", "tuple",
               "judge A", "judge B", "decision", "note"])
    dv_bool = DataValidation(type="list", formula1='"TRUE,FALSE"', allow_blank=True)
    dv_cov = DataValidation(type="list", formula1='"' + ",".join(COVERAGE_VALUES) + '"', allow_blank=True)
    wd.add_data_validation(dv_bool)
    wd.add_data_validation(dv_cov)
    for i in disputed:
        wd.append([i["item_id"], i["key"], i["run"], i["field"], i.get("text", ""), i.get("slot", ""),
                   tuple_text(i["tuple"]) if "tuple" in i else "(whole tuple set)",
                   str(i["A"]), str(i["B"]), "", ""])
        (dv_cov if i["kind"] == "coverage" else dv_bool).add(f"J{wd.max_row}")
    style(wd, {"A": 22, "B": 9, "C": 5, "D": 16, "E": 28, "F": 20, "G": 60, "H": 12, "I": 12, "J": 14, "K": 30})

    wsp = wb.create_sheet("spot_check")
    wsp.append(["spot_id", "case_key", "run", "template", "tuple", "judges' verdict", "judges' reasons",
                "human_verdict", "note"])
    dv_v = DataValidation(type="list", formula1='"correct,incorrect"', allow_blank=True)
    wsp.add_data_validation(dv_v)
    for r in spot_rows:
        wsp.append([r["spot_id"], r["key"], r["run"], r["template"], r["tuple"], r["verdict"], r["problems"], "", ""])
        dv_v.add(f"H{wsp.max_row}")
    style(wsp, {"A": 12, "B": 9, "C": 5, "D": 9, "E": 60, "F": 12, "G": 40, "H": 14, "I": 30})

    wr = wb.create_sheet("responses")
    wr.append(["case_key", "run", "case (input to MedCheck)", "MedCheck response text", "MedCheck tuples"])
    for (k, run) in resp:
        g = gens[(k, run)]
        wr.append([k, run, g["user_message"], g["plain_text"],
                   "\n".join(f"{n}. {tuple_text(t)}" for n, t in enumerate(g["reasoning_tuples"], 1))])
    style(wr, {"A": 9, "B": 5, "C": 60, "D": 80, "E": 60})
    wb.save(OUT / "human_review.xlsx")


if __name__ == "__main__":
    main()
