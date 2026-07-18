from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


SCRIPT = (
    Path(__file__).parents[1]
    / "skills"
    / "daily-bookcast"
    / "scripts"
    / "runtime_guard.py"
)
SPEC = importlib.util.spec_from_file_location("runtime_guard", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def test_budget_phases_follow_absolute_deadlines() -> None:
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    expected = (
        (39, "research"),
        (40, "outline"),
        (49, "outline"),
        (50, "chunk_one"),
        (209, "chunk_one"),
        (210, "chunk_two"),
        (324, "chunk_two"),
        (325, "chunk_three"),
        (439, "chunk_three"),
        (440, "recovery"),
        (454, "recovery"),
        (455, "finalize"),
        (474, "finalize"),
        (475, "content_seal"),
        (476, "emergency"),
        (480, "expired"),
    )
    for seconds, phase in expected:
        result = MODULE.budget_status(started, started + timedelta(seconds=seconds))
        assert result["phase"] == phase


def test_budget_status_reserves_25_seconds_for_atomic_finish() -> None:
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)

    writing = MODULE.budget_status(
        started, started + timedelta(seconds=439, milliseconds=999)
    )
    recovering = MODULE.budget_status(started, started + timedelta(seconds=440))
    finalizing = MODULE.budget_status(started, started + timedelta(seconds=455))

    assert MODULE.NORMAL_CONTENT_STOP_SECONDS == 440
    assert MODULE.CONTENT_WRITE_DEADLINE_SECONDS == 455
    assert MODULE.FINISH_START_DEADLINE_SECONDS == 475
    assert writing["phase"] == "chunk_three"
    assert recovering["phase"] == "recovery"
    assert finalizing["phase"] == "finalize"
    assert finalizing["remaining_seconds"] == 25
    assert "禁止发起新正文调用" in str(finalizing["instruction"])
    assert "立即" in str(finalizing["instruction"])


def test_state_contains_hard_deadline() -> None:
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    state = MODULE.build_state(started)
    hard_deadline = MODULE.parse_timestamp(state["emergency_deadline"])
    assert (hard_deadline - started).total_seconds() == 480


def make_valid_transcript() -> str:
    paragraphs = [
        "你好，欢迎每天听本书。今天为你解读的是《测试之书》。"
        "这本书追问一个重要问题：人为什么会改变？"
    ]
    for section in ("第一部分", "第二部分", "第三部分"):
        paragraphs.append(section)
        for index in range(18):
            paragraphs.append(
                f"在{section}里，这是第{index + 1}个具体场景。"
                "我们先看人物遇到了什么，再看他的选择为什么改变结果。"
                "不过，事情没有表面上那么简单，因为新的证据把问题推向了下一层。"
                "换句话说，作者在解释结论怎样一步一步成立。"
                "接下来，我们把这个线索放回整本书，就会发现它改变的是理解问题的方式。"
            )
    paragraphs.append(
        "最后回到开场的问题，改变来自看见新的证据，也来自愿意承担选择的后果。"
        "这就是这本书最值得记住的地方。"
    )
    return "\n\n".join(paragraphs)


def run_guard(*args: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *(str(arg) for arg in args)],
        capture_output=True,
        check=False,
        encoding="utf-8",
    )


def record_required_checkpoints(state: Path, transcript: Path) -> None:
    for stage, _ in enumerate(MODULE.PROGRESS_CHECKPOINTS, start=1):
        result = run_guard(
            "checkpoint",
            state,
            transcript,
            "--stage",
            stage,
        )
        assert result.returncode == 0, result.stderr or result.stdout


def test_progress_checkpoint_reports_targets_without_invalidating(
    tmp_path: Path,
) -> None:
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    transcript = tmp_path / "transcript.txt"
    transcript.write_text("这是一段测试文字。" * 300, encoding="utf-8")

    passing = MODULE.checkpoint_status(
        started,
        started + timedelta(seconds=210),
        transcript,
        min_chars=1500,
        max_elapsed=210,
    )
    late = MODULE.checkpoint_status(
        started,
        started + timedelta(seconds=256),
        transcript,
        min_chars=1500,
        max_elapsed=210,
    )
    short = MODULE.checkpoint_status(
        started,
        started + timedelta(seconds=200),
        transcript,
        min_chars=4000,
        max_elapsed=325,
    )

    assert passing["passed"] is True
    assert late["passed"] is True
    assert late["schedule_target_met"] is False
    assert short["passed"] is True
    assert short["character_target_met"] is False


def test_final_checkpoint_uses_475_second_boundary_and_keeps_480_hard_limit(
    tmp_path: Path,
) -> None:
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    transcript = tmp_path / "transcript.txt"
    transcript.write_text("字" * 7000, encoding="utf-8")

    on_time = MODULE.checkpoint_status(
        started,
        started + timedelta(seconds=474.999),
        transcript,
        min_chars=6900,
        max_elapsed=475,
    )
    late = MODULE.checkpoint_status(
        started,
        started + timedelta(seconds=475.001),
        transcript,
        min_chars=6900,
        max_elapsed=475,
    )

    assert MODULE.FINAL_CHECKPOINT == (6900, 475.0)
    assert MODULE.CONTENT_SEAL_SECONDS == 476
    assert on_time["passed"] is True
    assert late["passed"] is False
    assert MODULE.PHASES[-1][0] == 480


def test_first_checkpoint_treats_1400_characters_as_soft_shortfall(
    tmp_path: Path,
) -> None:
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    transcript = tmp_path / "transcript.txt"
    transcript.write_text("字" * 1400, encoding="utf-8")

    result = MODULE.checkpoint_status(
        started,
        started + timedelta(seconds=211.079),
        transcript,
        min_chars=1500,
        max_elapsed=210,
    )

    assert MODULE.PROGRESS_CHECKPOINTS[0] == (1500, 210.0)
    assert result["passed"] is True
    assert result["character_target_met"] is False
    assert result["schedule_target_met"] is False
    assert result["warnings"]


def test_first_checkpoint_accepts_complete_block_and_warns_when_late(
    tmp_path: Path,
) -> None:
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    transcript = tmp_path / "transcript.txt"
    transcript.write_text("字" * 2026, encoding="utf-8")

    on_time = MODULE.checkpoint_status(
        started,
        started + timedelta(seconds=248.393),
        transcript,
        min_chars=1500,
        max_elapsed=210,
    )
    late = MODULE.checkpoint_status(
        started,
        started + timedelta(seconds=255.001),
        transcript,
        min_chars=1500,
        max_elapsed=210,
    )

    assert MODULE.PROGRESS_CHECKPOINTS[0] == (1500, 210.0)
    assert on_time["passed"] is True
    assert late["passed"] is True
    assert late["schedule_target_met"] is False


def test_second_checkpoint_uses_4000_character_325_second_soft_target(
    tmp_path: Path,
) -> None:
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    transcript = tmp_path / "transcript.txt"
    transcript.write_text("字" * 4115, encoding="utf-8")

    on_time = MODULE.checkpoint_status(
        started,
        started + timedelta(seconds=313.309),
        transcript,
        min_chars=4000,
        max_elapsed=325,
    )
    late = MODULE.checkpoint_status(
        started,
        started + timedelta(seconds=325.001),
        transcript,
        min_chars=4000,
        max_elapsed=325,
    )

    assert MODULE.PROGRESS_CHECKPOINTS[1] == (4000, 325.0)
    assert on_time["passed"] is True
    assert late["passed"] is True
    assert late["schedule_target_met"] is False


def test_finish_records_the_final_checkpoint_in_the_same_atomic_call(
    tmp_path: Path,
) -> None:
    state = tmp_path / "runtime-state.json"
    transcript = tmp_path / "transcript.txt"
    transcript.write_text(make_valid_transcript(), encoding="utf-8")
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    assert (
        run_guard(
            "start", state, "--started-at", MODULE.render_timestamp(started)
        ).returncode
        == 0
    )

    for stage, elapsed in ((1, 180), (2, 300)):
        result = run_guard(
            "checkpoint",
            state,
            transcript,
            "--stage",
            stage,
            "--now",
            MODULE.render_timestamp(started + timedelta(seconds=elapsed)),
        )
        assert result.returncode == 0, result.stderr or result.stdout

    final_mtime = started.timestamp() + 449
    os.utime(transcript, (final_mtime, final_mtime))
    result = run_guard(
        "finish",
        state,
        "--completed-at",
        MODULE.render_timestamp(started + timedelta(seconds=470)),
        "--transcript",
        transcript,
        "--title",
        "测试之书",
    )

    assert result.returncode == 0, result.stderr or result.stdout
    state_payload = json.loads(state.read_text(encoding="utf-8"))
    assert len(state_payload["checkpoints"]) == 3
    assert state_payload["checkpoints"][-1]["max_elapsed_seconds"] == 475.0
    assert state_payload["checkpoints"][-1]["passed"] is True
    meta = json.loads((tmp_path / "generation-meta.json").read_text(encoding="utf-8"))
    assert meta["passed"] is True


def test_soft_checkpoint_delay_does_not_invalidate_finish(tmp_path: Path) -> None:
    state = tmp_path / "runtime-state.json"
    transcript = tmp_path / "transcript.txt"
    transcript.write_text(make_valid_transcript(), encoding="utf-8")
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    assert (
        run_guard(
            "start", state, "--started-at", MODULE.render_timestamp(started)
        ).returncode
        == 0
    )
    missed = run_guard(
        "checkpoint",
        state,
        transcript,
        "--stage",
        1,
        "--now",
        MODULE.render_timestamp(started + timedelta(seconds=256)),
    )
    assert missed.returncode == 0

    final_mtime = started.timestamp() + 449
    os.utime(transcript, (final_mtime, final_mtime))
    result = run_guard(
        "finish",
        state,
        "--completed-at",
        MODULE.render_timestamp(started + timedelta(seconds=470)),
        "--transcript",
        transcript,
        "--title",
        "测试之书",
    )

    assert result.returncode == 0, result.stderr or result.stdout
    state_payload = json.loads(state.read_text(encoding="utf-8"))
    assert "invalidated_at" not in state_payload
    assert state_payload["checkpoints"][0]["schedule_target_met"] is False
    meta = json.loads((tmp_path / "generation-meta.json").read_text(encoding="utf-8"))
    assert meta["passed"] is True


def test_measure_reports_progress_without_mutating_or_exposing_checkpoint_floor(
    tmp_path: Path,
) -> None:
    state = tmp_path / "runtime-state.json"
    transcript = tmp_path / "transcript.txt"
    transcript.write_text("这是一次非破坏性计数。" * 20, encoding="utf-8")
    assert (
        run_guard("start", state, "--started-at", "2026-07-17T00:00:00Z").returncode
        == 0
    )
    before = state.read_bytes()

    result = run_guard(
        "measure",
        state,
        transcript,
        "--now",
        "2026-07-17T00:02:00Z",
    )

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(result.stdout)
    assert payload["characters"] == MODULE.visible_length(
        transcript.read_text(encoding="utf-8")
    )
    assert payload["elapsed_seconds"] == 120
    assert "min_characters" not in payload
    assert state.read_bytes() == before


def test_early_character_shortfall_allows_one_later_passing_checkpoint(
    tmp_path: Path,
) -> None:
    state = tmp_path / "runtime-state.json"
    transcript = tmp_path / "transcript.txt"
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    assert (
        run_guard(
            "start", state, "--started-at", MODULE.render_timestamp(started)
        ).returncode
        == 0
    )

    staged_checks = (
        (1, 1400, 212, 0),
        (2, 3900, 326, 0),
        (2, 4200, 340, 0),
    )
    for stage, characters, elapsed, expected_code in staged_checks:
        transcript.write_text("字" * characters, encoding="utf-8")
        result = run_guard(
            "checkpoint",
            state,
            transcript,
            "--stage",
            stage,
            "--now",
            MODULE.render_timestamp(started + timedelta(seconds=elapsed)),
        )
        assert result.returncode == expected_code, result.stderr or result.stdout

    transcript.write_text(make_valid_transcript(), encoding="utf-8")
    final_mtime = started.timestamp() + 449
    os.utime(transcript, (final_mtime, final_mtime))

    result = run_guard(
        "finish",
        state,
        "--completed-at",
        MODULE.render_timestamp(started + timedelta(seconds=470)),
        "--transcript",
        transcript,
        "--title",
        "测试之书",
    )

    assert result.returncode == 0, result.stderr or result.stdout
    state_payload = json.loads(state.read_text(encoding="utf-8"))
    assert "invalidated_at" not in state_payload
    assert sum(record["passed"] is True for record in state_payload["checkpoints"]) == 4


def test_finish_rejects_invalid_transcript_with_failure_meta(
    tmp_path: Path,
) -> None:
    state = tmp_path / "runtime-state.json"
    transcript = tmp_path / "transcript.txt"
    transcript.write_text(make_valid_transcript() + "\n\n## 参考资料", encoding="utf-8")
    assert run_guard("start", state).returncode == 0
    record_required_checkpoints(state, transcript)

    result = run_guard(
        "finish",
        state,
        "--transcript",
        transcript,
        "--title",
        "测试之书",
    )

    assert result.returncode == 2
    payload = json.loads(
        (tmp_path / "generation-meta.json").read_text(encoding="utf-8")
    )
    assert payload["passed"] is False
    assert payload["format_check_passed"] is False
    assert payload["failure_reason"] == "transcript format check failed"


def test_finish_atomically_checks_transcript_and_uses_default_meta_path(
    tmp_path: Path,
) -> None:
    state = tmp_path / "runtime-state.json"
    transcript = tmp_path / "transcript.txt"
    transcript.write_text(make_valid_transcript(), encoding="utf-8")
    assert run_guard("start", state).returncode == 0
    record_required_checkpoints(state, transcript)

    result = run_guard(
        "finish",
        state,
        "--transcript",
        transcript,
        "--title",
        "测试之书",
    )

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(
        (tmp_path / "generation-meta.json").read_text(encoding="utf-8")
    )
    assert payload["format_check_passed"] is True
    assert payload["format_metrics"]["non_whitespace_characters"] >= 6900
    assert payload["duration_seconds"] <= 480
    assert payload["passed"] is True


def test_finish_fails_before_format_check_after_hard_deadline(tmp_path: Path) -> None:
    state = tmp_path / "runtime-state.json"
    transcript = tmp_path / "transcript.txt"
    transcript.write_text(make_valid_transcript(), encoding="utf-8")
    assert (
        run_guard("start", state, "--started-at", "2026-07-17T00:00:00Z").returncode
        == 0
    )

    result = run_guard(
        "finish",
        state,
        "--completed-at",
        "2026-07-17T00:08:01Z",
        "--transcript",
        transcript,
        "--title",
        "测试之书",
    )

    assert result.returncode == 1
    payload = json.loads(
        (tmp_path / "generation-meta.json").read_text(encoding="utf-8")
    )
    assert payload["duration_seconds"] == 481
    assert payload["format_check_passed"] is False
    assert "before format check" in payload["failure_reason"]
    assert "format_metrics" not in payload


def test_finish_accepts_missing_soft_checkpoint_evidence(tmp_path: Path) -> None:
    state = tmp_path / "runtime-state.json"
    transcript = tmp_path / "transcript.txt"
    transcript.write_text(make_valid_transcript(), encoding="utf-8")
    assert run_guard("start", state).returncode == 0

    result = run_guard(
        "finish",
        state,
        "--transcript",
        transcript,
        "--title",
        "测试之书",
    )

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(
        (tmp_path / "generation-meta.json").read_text(encoding="utf-8")
    )
    assert payload["passed"] is True


def test_finish_rejects_transcript_modified_after_content_write_deadline(
    tmp_path: Path,
) -> None:
    state = tmp_path / "runtime-state.json"
    transcript = tmp_path / "transcript.txt"
    transcript.write_text(make_valid_transcript(), encoding="utf-8")
    assert run_guard("start", state).returncode == 0
    record_required_checkpoints(state, transcript)
    state_payload = json.loads(state.read_text(encoding="utf-8"))
    started_at = MODULE.parse_timestamp(state_payload["started_at"])
    late_mtime = started_at.timestamp() + MODULE.CONTENT_WRITE_DEADLINE_SECONDS + 1
    os.utime(transcript, (late_mtime, late_mtime))

    result = run_guard(
        "finish",
        state,
        "--transcript",
        transcript,
        "--title",
        "测试之书",
    )

    assert result.returncode == 1
    payload = json.loads(
        (tmp_path / "generation-meta.json").read_text(encoding="utf-8")
    )
    assert any(
        "modified after the content write deadline" in error
        for error in payload["checkpoint_errors"]
    )


def test_late_intermediate_checkpoint_warns_without_invalidating_runtime(
    tmp_path: Path,
) -> None:
    state = tmp_path / "runtime-state.json"
    transcript = tmp_path / "transcript.txt"
    transcript.write_text("字" * 1400, encoding="utf-8")
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    assert (
        run_guard(
            "start", state, "--started-at", MODULE.render_timestamp(started)
        ).returncode
        == 0
    )

    result = run_guard(
        "checkpoint",
        state,
        transcript,
        "--stage",
        1,
        "--now",
        MODULE.render_timestamp(started + timedelta(seconds=211.567)),
    )

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(result.stdout)
    assert payload["schedule_target_met"] is False
    assert payload["character_target_met"] is False
    assert payload["runtime_valid"] is True
    assert payload["warnings"]
    state_payload = json.loads(state.read_text(encoding="utf-8"))
    assert "invalidated_at" not in state_payload


def test_finish_accepts_valid_transcript_after_soft_checkpoint_warnings(
    tmp_path: Path,
) -> None:
    state = tmp_path / "runtime-state.json"
    transcript = tmp_path / "transcript.txt"
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    assert (
        run_guard(
            "start", state, "--started-at", MODULE.render_timestamp(started)
        ).returncode
        == 0
    )
    for stage, characters, elapsed in ((1, 1400, 212), (2, 3900, 326)):
        transcript.write_text("字" * characters, encoding="utf-8")
        result = run_guard(
            "checkpoint",
            state,
            transcript,
            "--stage",
            stage,
            "--now",
            MODULE.render_timestamp(started + timedelta(seconds=elapsed)),
        )
        assert result.returncode == 0, result.stderr or result.stdout

    transcript.write_text(make_valid_transcript(), encoding="utf-8")
    final_mtime = started.timestamp() + 449
    os.utime(transcript, (final_mtime, final_mtime))
    result = run_guard(
        "finish",
        state,
        "--completed-at",
        MODULE.render_timestamp(started + timedelta(seconds=470)),
        "--transcript",
        transcript,
        "--title",
        "测试之书",
    )

    assert result.returncode == 0, result.stderr or result.stdout
    meta = json.loads((tmp_path / "generation-meta.json").read_text(encoding="utf-8"))
    assert meta["passed"] is True


def test_finish_rejects_transcript_written_after_455_seconds(tmp_path: Path) -> None:
    state = tmp_path / "runtime-state.json"
    transcript = tmp_path / "transcript.txt"
    transcript.write_text(make_valid_transcript(), encoding="utf-8")
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    assert (
        run_guard(
            "start", state, "--started-at", MODULE.render_timestamp(started)
        ).returncode
        == 0
    )
    late_mtime = started.timestamp() + 455.001
    os.utime(transcript, (late_mtime, late_mtime))

    result = run_guard(
        "finish",
        state,
        "--completed-at",
        MODULE.render_timestamp(started + timedelta(seconds=470)),
        "--transcript",
        transcript,
        "--title",
        "测试之书",
    )

    assert result.returncode == 1
    payload = json.loads(
        (tmp_path / "generation-meta.json").read_text(encoding="utf-8")
    )
    assert "modified after the content write deadline" in " ".join(
        payload["checkpoint_errors"]
    )


def test_finish_rejects_start_after_475_seconds(tmp_path: Path) -> None:
    state = tmp_path / "runtime-state.json"
    transcript = tmp_path / "transcript.txt"
    transcript.write_text(make_valid_transcript(), encoding="utf-8")
    started = datetime(2026, 7, 17, tzinfo=timezone.utc)
    assert (
        run_guard(
            "start", state, "--started-at", MODULE.render_timestamp(started)
        ).returncode
        == 0
    )
    final_mtime = started.timestamp() + 450
    os.utime(transcript, (final_mtime, final_mtime))

    result = run_guard(
        "finish",
        state,
        "--completed-at",
        MODULE.render_timestamp(started + timedelta(seconds=475.001)),
        "--transcript",
        transcript,
        "--title",
        "测试之书",
    )

    assert result.returncode == 1
    payload = json.loads(
        (tmp_path / "generation-meta.json").read_text(encoding="utf-8")
    )
    assert "finish started after 475 seconds" in " ".join(payload["checkpoint_errors"])
