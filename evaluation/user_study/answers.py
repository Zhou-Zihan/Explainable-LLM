"""Answer key for the USMLE items and extraction of the option an LLM response selects."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tuple_extraction"))
from common import DATA, chat_json  # noqa: E402

EXTRACTOR = "openai/gpt-4.1-mini"


def answer_key():
    """key -> correct option letter, using the same MC-NJ filtering as database/usmle2022-process/process.py."""
    import pandas as pd
    d = pd.read_csv(DATA / "usmle2022-process" / "USMLE-Step3.csv")
    f = d[d["Type of Question"] == "MC-NJ"].reset_index()
    out = {}
    for i, r in f.iterrows():
        m = re.match(r"\s*\(([A-H])\)", str(r["Correct response"]))
        out[i] = m.group(1) if m else None
    return out


PROMPT = """Below are a multiple-choice question and an assistant's answer. Which option does the answer finally select?
Return JSON only: {{"letter": "A"|"B"|...|"NONE"}} (NONE if it selects no option or several).

Options: {options}

Answer:
{answer}"""


def selected_option(client, options, answer_text):
    opts = "; ".join(f"({chr(65 + i)}) {o}" for i, o in enumerate(options))
    obj, _, _ = chat_json(client, EXTRACTOR, [{"role": "user", "content": PROMPT.format(options=opts, answer=answer_text[-3000:])}],
                          max_tokens=50)
    return obj.get("letter", "NONE")
