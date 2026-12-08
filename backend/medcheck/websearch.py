"""Supplementary web search through the Serper Google Search API (cached)."""
from urllib.parse import urlparse

import requests

from .cache import cached
from .config import SERPER_API_KEY


def search(query, num=5):
    def compute():
        r = requests.post("https://google.serper.dev/search", timeout=30,
                          headers={"X-API-KEY": SERPER_API_KEY, "Content-Type": "application/json"},
                          json={"q": query, "num": num})
        r.raise_for_status()
        js = r.json()
        out = {"query": query, "answer_box": None, "knowledge_graph": None, "results": []}
        if js.get("answerBox"):
            ab = js["answerBox"]
            out["answer_box"] = {"text": ab.get("snippet") or ab.get("answer") or "", "link": ab.get("link")}
        if js.get("knowledgeGraph"):
            kg = js["knowledgeGraph"]
            out["knowledge_graph"] = {"title": kg.get("title"), "text": kg.get("description") or "",
                                      "link": kg.get("descriptionLink")}
        for o in js.get("organic", [])[:num]:
            out["results"].append({"title": o.get("title"), "snippet": o.get("snippet"), "link": o.get("link"),
                                   "domain": urlparse(o.get("link", "")).netloc.replace("www.", "")})
        return out

    return cached("serper.search", [query, num], compute)
