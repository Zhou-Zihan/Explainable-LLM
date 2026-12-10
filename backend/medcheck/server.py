"""MedCheck study server.

Routes (the front-end dev server proxies /api/* to these paths):
  GET  /study/config               study configuration (questions, questionnaires)
  GET  /study/plan/<pid>           counterbalanced plan for a participant
  GET  /study/case/<key>           precomputed case material (MedCheck structure + evidence)
  POST /study/log                  append an event or answer record for a participant
  POST /chat                       live MedCheck turn: generate a response and rebuild the structure

Run: python -m medcheck.server   (from backend/, port 8047)
"""
import json
import re
import threading
import time
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory

from . import llm
from .config import MEDCHECK_MODEL, REPLY_PROMPT, REPO, SYSTEM_PROMPT
from .pipeline import process

STUDY = REPO / "evaluation" / "user_study"
MATERIALS = STUDY / "materials"
DATA = STUDY / "study_data"
CONFIG = STUDY / "study_config.json"
FRONTEND_DIST = REPO / "frontend" / "dist"

app = Flask(__name__)
_log_lock = threading.Lock()


class _StripApiPrefix:
    """The front end calls /api/...; the dev server strips the prefix, and so does this middleware when
    Flask serves the built front end directly (remote sessions)."""

    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        path = environ.get("PATH_INFO", "")
        if path.startswith("/api/"):
            environ["PATH_INFO"] = path[len("/api"):]
        return self.wsgi_app(environ, start_response)


app.wsgi_app = _StripApiPrefix(app.wsgi_app)


def _config():
    return json.loads(CONFIG.read_text())


@app.get("/study/config")
def study_config():
    return jsonify(_config())


def plan_for(pid):
    """Latin square: participant n gets sequence n mod 4; the order of the two cases within each set
    alternates with n // 4 and between the two blocks, so each case appears first equally often."""
    cfg = _config()
    m = re.search(r"\d+", pid)
    n = int(m.group(0)) - 1 if m else 0
    seq = cfg["sequences"][n % len(cfg["sequences"])]
    blocks = []
    for b, (interface, set_name) in enumerate(seq):
        cases = list(cfg["sets"][set_name])
        if (n // len(cfg["sequences"]) + b) % 2 == 1:
            cases.reverse()
        blocks.append({"interface": interface, "set": set_name, "cases": cases})
    return {"participant": pid, "index": n, "sequence": n % len(cfg["sequences"]),
            "practice_case": cfg["practice_case"], "blocks": blocks}


@app.get("/study/plan/<pid>")
def study_plan(pid):
    return jsonify(plan_for(pid))


@app.get("/study/case/<int:key>")
def study_case(key):
    path = MATERIALS / f"case_{key}.json"
    if not path.exists():
        abort(404)
    data = json.loads(path.read_text())
    # never send the answer key to the participant's browser
    for k in ("correct_option", "answer_correct", "selected_option"):
        data.pop(k, None)
    return jsonify(data)


@app.post("/study/log")
def study_log():
    rec = request.get_json(force=True) or {}
    pid = re.sub(r"[^A-Za-z0-9_-]", "", str(rec.get("participant", "")))[:32]
    if not pid:
        abort(400)
    rec["server_time"] = time.time()
    DATA.mkdir(parents=True, exist_ok=True)
    with _log_lock, open(DATA / f"{pid}.jsonl", "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return jsonify({"ok": True})


def _parse(raw):
    tuples, text = [], raw
    for m in re.findall(r"\{.*?\}", raw):
        try:
            obj = json.loads(m)
        except json.JSONDecodeError:
            continue
        tuples.append({k: [s.strip() for s in str(v).split(",")] for k, v in obj.items()})
        text = text.replace(m, "")
    lines = text.strip().split("\n")
    while lines and (not lines[-1].strip() or (len(lines[-1]) < 160 and re.search(r"reasoning steps?(\W*$|.*:\W*$)", lines[-1], re.I))):
        lines.pop()
    return "\n".join(lines).strip(), tuples


@app.post("/chat")
def chat():
    """Live mode. Body: {"turns": [{"user", "raw"}...], "message": "..."}. The history carries the full
    previous outputs (with JSON tuples) so the model keeps producing tuples in later turns."""
    body = request.get_json(force=True) or {}
    history = [{"role": "system", "content": "You're an excellent doctor. Follow the user's instructions carefully. "
                                             "Style your responses in Markdown."},
               {"role": "user", "content": SYSTEM_PROMPT.read_text()},
               {"role": "assistant", "content": REPLY_PROMPT.read_text()}]
    turns = body.get("turns", [])
    for t in turns:
        history += [{"role": "user", "content": t["user"]}, {"role": "assistant", "content": t["raw"]}]
    history.append({"role": "user", "content": body["message"]})
    raw, _ = llm.chat(MEDCHECK_MODEL, history)
    all_turns = []
    for t in turns + [{"user": body["message"], "raw": raw}]:
        plain, tuples = _parse(t["raw"])
        all_turns.append({"user": t["user"], "raw": t["raw"], "plain_text": plain, "reasoning_tuples": tuples})
    out = process(all_turns)
    out["raw_turns"] = [{"user": t["user"], "raw": t["raw"]} for t in all_turns]
    return jsonify(out)


# Production: serve the built front end (frontend/dist) from the same origin
@app.get("/")
@app.get("/<path:path>")
def static_files(path="index.html"):
    if FRONTEND_DIST.exists():
        target = FRONTEND_DIST / path
        if target.is_file():
            return send_from_directory(FRONTEND_DIST, path)
        return send_from_directory(FRONTEND_DIST, "index.html")
    abort(404)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8047, threaded=True, debug=False)
