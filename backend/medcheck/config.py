"""Paths and credentials. Secrets come from the repository-level .env (gitignored)."""
import os
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent


def _load_env():
    for path in (REPO / ".env", BACKEND / ".env"):
        if path.exists():
            for line in path.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"'))


_load_env()

OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
OPENAI_BASE_URL = os.environ.get("OPENAI_BASE_URL") or os.environ.get("OPENAI_API_BASE") or "https://api.zjuqx.cn/v1"
MEDCHECK_MODEL = os.environ.get("MEDCHECK_MODEL", "openai/gpt-4o-mini")
# Model that matches web-stated contraindications to the patient's conditions (stricter than the generator)
CONFLICT_MODEL = os.environ.get("MEDCHECK_CONFLICT_MODEL", "openai/gpt-4.1")
UMLS_API_KEY = os.environ.get("UMLS_API_KEY")
SERPER_API_KEY = os.environ.get("SERPER_API_KEY")
DRUGBANK_DB = Path(os.environ.get("DRUGBANK_DB", BACKEND / "database" / "full_database.db"))
CACHE_DB = Path(os.environ.get("MEDCHECK_CACHE", BACKEND / "cache" / "medcheck_cache.sqlite3"))
SYSTEM_PROMPT = BACKEND / "system_prompt.txt"
REPLY_PROMPT = BACKEND / "reply_prompt.txt"
