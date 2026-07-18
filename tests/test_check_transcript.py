from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


SCRIPT = (
    Path(__file__).parents[1]
    / "skills"
    / "daily-bookcast"
    / "scripts"
    / "check_transcript.py"
)
SPEC = importlib.util.spec_from_file_location("check_transcript", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def make_valid_transcript() -> str:
    paragraphs = [
        "你好，欢迎每天听本书。今天为你解读的是《测试之书》。这本书追问一个重要问题：人为什么会改变？"
    ]
    for section in ("第一部分", "第二部分", "第三部分"):
        paragraphs.append(section)
        for index in range(18):
            paragraphs.append(
                f"在{section}里，这是第{index + 1}个具体场景。我们先看人物遇到了什么，再看他的选择为什么改变结果。"
                "不过，事情没有表面上那么简单，因为新的证据把问题推向了下一层。"
                "换句话说，作者不是只给结论，而是在解释结论怎样一步一步成立。"
                "接下来，我们把这个线索放回整本书，就会发现它真正改变的是理解问题的方式。"
            )
    paragraphs.append(
        "最后回到开场的问题，改变来自看见新的证据，也来自愿意承担选择的后果。这就是这本书最值得记住的地方。"
    )
    return "\n\n".join(paragraphs)


def test_valid_transcript_passes() -> None:
    result = MODULE.analyze_text(make_valid_transcript(), title="测试之书")
    assert result["passed"] is True, result
    assert not [issue for issue in result["issues"] if issue["severity"] == "error"]


def test_markdown_and_placeholder_fail() -> None:
    text = make_valid_transcript() + "\n\n## 参考资料\n\nTODO"
    result = MODULE.analyze_text(text, title="测试之书")
    codes = {issue["code"] for issue in result["issues"]}
    assert result["passed"] is False
    assert "markdown_heading" in codes
    assert "placeholder" in codes


def test_fake_identity_fails() -> None:
    text = make_valid_transcript().replace(
        "你好，欢迎每天听本书。",
        "你好，欢迎每天听本书，我是虚构主播。",
        1,
    )
    result = MODULE.analyze_text(text, title="测试之书")
    codes = {issue["code"] for issue in result["issues"]}
    assert result["passed"] is False
    assert "fake_identity" in codes


def test_short_transcript_fails() -> None:
    result = MODULE.analyze_text(
        "你好，欢迎每天听本书。今天为你解读的是《测试之书》。",
        title="测试之书",
    )
    codes = {issue["code"] for issue in result["issues"]}
    assert result["passed"] is False
    assert "too_short" in codes


def test_low_oral_navigation_is_a_warning() -> None:
    paragraphs = ["你好，欢迎每天听本书。今天为你解读的是《测试之书》。"]
    for section in ("第一部分", "第二部分", "第三部分"):
        paragraphs.append(section)
        for index in range(32):
            paragraphs.append(
                f"{section}的第{index + 1}个场景呈现人物面对的选择。这个选择带来新的证据，也改变了后续结果。"
                "材料支持当前结论，具体因果已经交代清楚。新的情节继续推动故事向前发展。"
            )
    result = MODULE.analyze_text("\n\n".join(paragraphs), title="测试之书")
    codes = {issue["code"] for issue in result["issues"]}
    assert result["passed"] is True
    assert "few_oral_markers" in codes
