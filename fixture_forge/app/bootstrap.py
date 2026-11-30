"""首次启动的样例初始化。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .workspace import ensure_seed as _ensure_seed

ROOT = Path(__file__).resolve().parents[2]
SEED_PATH = ROOT / "data" / "seed.json"


def ensure_seed(api: Any) -> dict[str, Any] | None:
    return _ensure_seed(api, SEED_PATH)


__all__ = ["SEED_PATH", "ensure_seed"]
