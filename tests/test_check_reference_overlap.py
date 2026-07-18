from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


SCRIPT = Path(__file__).with_name("check_reference_overlap.py")
SPEC = importlib.util.spec_from_file_location("check_reference_overlap", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def test_short_boilerplate_overlap_passes() -> None:
    result = MODULE.analyze_overlap(
        "你好，欢迎每天听本书。今天讲参考作品。",
        "你好，欢迎每天听本书。今天讲另一部作品。",
        min_match=30,
    )
    assert result["passed"] is True


def test_long_exact_copy_fails() -> None:
    copied = "这是一段不能直接复制的参考语料" * 10
    result = MODULE.analyze_overlap(
        f"开场{copied}结尾",
        f"另一开场{copied}另一结尾",
        min_match=80,
    )
    assert result["passed"] is False
    assert result["longest_exact_match"] >= 80
