from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = ROOT / "skills" / "daily-bookcast"


def _read(relative_path: str) -> str:
    return (SKILL_ROOT / relative_path).read_text(encoding="utf-8")


def test_specific_evidence_load_is_enforced_across_workflow() -> None:
    required_markers = {
        "SKILL.md": (
            "具名研究方法及结果",
            "两个原书案例",
            "直接导火索",
            "人物能力和状态变化",
        ),
        "references/research-and-fact-checking.md": (
            "题材最小证据载荷",
            "至少三个不同章节",
            "三个生产块各分配至少一项载荷",
        ),
        "references/style-core.md": (
            "主体约三成五到五成",
            "具体人物、事件与选择约占主体一半",
            "连续两段抽象解释后",
        ),
        "references/quality-gates.md": (
            "两个承担不同论证动作的原书案例",
            "所知、选择、代价、后果",
            "不得达到交付线",
        ),
        "references/genre-patterns.md": (
            "具体证据载荷",
            "研究方法与结果",
            "当事人当时知道什么",
        ),
    }

    for relative_path, markers in required_markers.items():
        content = _read(relative_path)
        for marker in markers:
            assert marker in content, f"{relative_path} 缺少证据载荷规则：{marker}"


def test_quality_revision_preserves_eight_minute_runtime_contract() -> None:
    skill = _read("SKILL.md")
    quality_gates = _read("references/quality-gates.md")

    for marker in (
        "第 440 秒是正常正文停止点",
        "第 455 秒是正文绝对封口",
        "第 475 秒是 `finish` 启动硬门",
        "墙钟硬上限为 480 秒",
        "前 40 秒",
        "第 40 至 50 秒",
        "第 50 至 210 秒",
        "第一检查返回后至第 325 秒",
        "第二检查返回后至第 440 秒",
        "第 440 至 455 秒",
        "第 455 至 475 秒",
        "正常路径不要先调用 `measure`",
        "不再额外运行 `finish --help`",
        "正常路径不要在研究、提纲、块间或最终提交前例行运行",
        "第一块明确规划约 1650 至 1750 个非空白字符",
        "第二块新增约 2450 至 2600 字",
        "第三块后不再单独运行 `measure`、checkpoint 或格式检查",
        "完成最终计数、格式检查和元数据写入",
    ):
        assert marker in skill

    assert "墙钟时间超过 480 秒" in quality_gates
    assert "前两块落盘后直接运行编号 `checkpoint`" in quality_gates
    assert "正常路径不得在它前面额外运行 `measure` 或 `status`" in quality_gates
    for hidden_floor in ("1100", "1300", "2800", "4500"):
        assert hidden_floor not in skill


def test_final_block_reserves_atomic_finish_window() -> None:
    skill = _read("SKILL.md")
    quality_gates = _read("references/quality-gates.md")

    for content in (skill, quality_gates):
        assert "第 440 秒" in content
        assert "第 455 秒正文绝对封口" in content
        assert "第 475 秒" in content
        assert "约 7000 至 7150 字" in content
        assert "100 至 250 字估长余量" in content


def test_high_risk_claim_semantics_are_guarded_across_workflow() -> None:
    required_markers = {
        "SKILL.md": (
            "高风险主张卡",
            "主体、否定词、比较方向、适用范围、确定程度和时间标签",
            "第三块写入调用内部再扫一遍全部四到六张卡",
        ),
        "references/research-and-fact-checking.md": (
            "极性和方向",
            "文本或来源明示、角色或作者推测",
            "创作、出版、故事发生",
        ),
        "references/genre-patterns.md": (
            "文本明示、叙述者或角色推测、讲稿解释",
            "体细胞、胚胎、生殖系或可遗传层级",
            "只用于事实底稿核对",
        ),
        "references/style-core.md": (
            "不要为了语气有力删掉否定、范围或可能性",
            "不连续复用固定四项句模",
        ),
        "references/quality-gates.md": (
            "漏掉否定、交换主客体、写反增减方向",
            "四到六项最高风险内容建立主张卡",
            "第三块依据第二项机器计数",
            "第三块正常在第 440 秒前落盘",
        ),
    }

    for relative_path, markers in required_markers.items():
        content = _read(relative_path)
        for marker in markers:
            assert marker in content, f"{relative_path} 缺少高风险语义规则：{marker}"


def test_cross_layer_bridge_claims_require_independent_evidence() -> None:
    required_markers = {
        "SKILL.md": (
            "桥接主张",
            "两端各自成立不等于",
            "确认桥接关系本身有证据",
        ),
        "references/research-and-fact-checking.md": (
            "桥接证据",
            "前件、后件和连接本身",
            "主线中的跨层桥接必须有独立证据",
        ),
        "references/genre-patterns.md": (
            "不自动证明其正式身份",
            "把中间连接当作独立的高风险桥接主张",
        ),
        "references/style-core.md": (
            "叙述顺畅不能代替证据",
            "不要顺手用“因此”“必然”“这就证明”",
        ),
        "references/quality-gates.md": (
            "有争议的跨层桥接",
            "两端证据不能替代桥接证据",
        ),
    }

    for relative_path, markers in required_markers.items():
        content = _read(relative_path)
        for marker in markers:
            assert marker in content, f"{relative_path} 缺少桥接主张规则：{marker}"


def test_history_timeline_edges_and_temporal_transitions_are_guarded() -> None:
    required_markers = {
        "SKILL.md": (
            "上一块尾节点",
            "前进型时间转场",
            "全稿时间线回放",
            "不新增工具往返",
        ),
        "references/research-and-fact-checking.md": (
            "时间节点链",
            "事实发生时间或可确认的相对顺序",
            "原书叙述位置、正文计划位置",
            "顺序未定",
        ),
        "references/genre-patterns.md": (
            "主题重组可以改变叙述顺序，不能暗改事实顺序",
            "直接连接两个历史事件节点",
            "时间前进断言",
            "明确标记回叙",
        ),
        "references/style-core.md": (
            "按时间边核对",
            "不要让口语导航词制造虚假先后",
        ),
        "references/quality-gates.md": (
            "关键节点相对顺序错误",
            "回到更早节点却使用前进型时间转场",
        ),
    }

    for relative_path, markers in required_markers.items():
        content = _read(relative_path)
        for marker in markers:
            assert marker in content, f"{relative_path} 缺少历史时间边规则：{marker}"
