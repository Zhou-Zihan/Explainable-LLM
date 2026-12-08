"""LLM access (OpenAI-compatible endpoint) for response generation and record structuring."""
import json
import re

from openai import OpenAI

from .cache import cached
from .config import OPENAI_API_KEY, OPENAI_BASE_URL

_client = None


def client():
    global _client
    if _client is None:
        _client = OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_BASE_URL)
    return _client


def chat(model, messages, temperature=0.0, max_tokens=2048):
    r = client().chat.completions.create(model=model, messages=messages, temperature=temperature, max_tokens=max_tokens)
    return r.choices[0].message.content, r.model


def json_call(model, prompt, ns, max_tokens=1500):
    """Cached single-prompt JSON call at temperature 0."""
    def compute():
        for _ in range(3):
            text, _ = chat(model, [{"role": "user", "content": prompt}], 0.0, max_tokens)
            m = re.search(r"\{.*\}|\[.*\]", text or "", re.S)
            if m:
                try:
                    return json.loads(m.group(0))
                except json.JSONDecodeError:
                    pass
        return None

    return cached(ns, [model, prompt], compute)
