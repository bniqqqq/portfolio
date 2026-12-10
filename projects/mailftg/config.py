import tomllib
from pathlib import Path


def load(path: Path) -> dict:
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    cfg["mail"].setdefault("folder", "INBOX")
    cfg["mail"].setdefault("interval_secs", 300)
    return cfg