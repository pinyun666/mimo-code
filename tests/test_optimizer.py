"""MiMo 优化器测试 — 验证 prompt 策略、错误恢复、性能追踪."""

import pytest
from mimo.adapter.optimizer import (
    MiMoOptimizationProfile,
    PromptStrategy,
    ErrorCategory,
    ErrorRecoveryAction,
    PerformanceTracker,
    TurnMetrics,
    get_recovery_action,
    sanitize_prompt,
    PROFILES,
    SENSITIVE_PHRASES,
    RECOVERY_STRATEGIES,
)


class TestOptimizationProfile:
    """优化配置档案测试."""

    def test_default_profile(self):
        profile = MiMoOptimizationProfile()
        assert profile.prompt_strategy == PromptStrategy.CHAINED
        assert profile.system_prompt_max_tokens == 500
        assert profile.context_window == 32000
        assert profile.vision_max_resolution == 1568
        assert profile.max_retries == 2

    def test_profile_presets(self):
        assert PROFILES["coding"].temperature == 0.2
        assert PROFILES["vision"].max_images_in_context == 5
        assert PROFILES["chat"].temperature == 0.5
        assert PROFILES["planning"].max_output_tokens == 600

    def test_profile_immutable_fields(self):
        """确保预设不会意外共享."""
        coding = PROFILES["coding"]
        vision = PROFILES["vision"]
        assert coding.temperature != vision.temperature


class TestSensitivePhrases:
    """敏感词替换测试."""

    def test_replace_overconfident(self):
        assert sanitize_prompt("你一定知道这个") == "请查找这个"
        assert sanitize_prompt("你应该知道怎么改") == "请确认怎么改"

    def test_replace_vague(self):
        assert sanitize_prompt("随便看看代码") == "列出并描述代码"
        assert sanitize_prompt("搞一下这个功能") == "实现以下需求这个功能"

    def test_no_false_positives(self):
        """不相关的文本不应该被修改."""
        original = "这是一个正常的句子，没有敏感词"
        assert sanitize_prompt(original) == original


class TestErrorRecovery:
    """错误恢复策略测试."""

    def test_all_categories_have_strategies(self):
        for category in ErrorCategory:
            assert category in RECOVERY_STRATEGIES, f"缺少 {category} 的恢复策略"

    def test_format_error_recovery(self):
        action = get_recovery_action(ErrorCategory.FORMAT)
        assert "XML" in action.retry_message
        assert action.adjust_temperature == 0.1

    def test_tool_not_found_recovery(self):
        action = get_recovery_action(
            ErrorCategory.TOOL_NOT_FOUND,
            tool_name="bad_tool",
            available_tools="read_file, grep",
        )
        assert "bad_tool" in action.retry_message
        assert "read_file" in action.retry_message
        assert action.suggest_alternative is True

    def test_hallucination_recovery(self):
        action = get_recovery_action(
            ErrorCategory.HALLUCINATION,
            reference="src/nonexistent.py",
        )
        assert "src/nonexistent.py" in action.retry_message
        assert action.adjust_temperature == 0.0  # 降低 temperature


class TestPerformanceTracker:
    """性能追踪器测试."""

    def test_empty_tracker(self):
        tracker = PerformanceTracker()
        assert "暂无数据" in tracker.summary()

    def test_record_and_summary(self):
        tracker = PerformanceTracker()
        tracker.record(TurnMetrics(
            turn_number=1,
            input_tokens=1000,
            output_tokens=500,
            tool_calls=5,
            tool_successes=4,
            tool_failures=1,
            latency_ms=2000.0,
        ))
        tracker.record(TurnMetrics(
            turn_number=2,
            input_tokens=800,
            output_tokens=300,
            tool_calls=3,
            tool_successes=3,
            tool_failures=0,
            latency_ms=1500.0,
        ))

        summary = tracker.summary()
        assert "2 轮" in summary
        assert "8" in summary  # total tool calls

    def test_turn_metrics_success_rate(self):
        m = TurnMetrics(
            turn_number=1,
            tool_calls=10,
            tool_successes=8,
            tool_failures=2,
        )
        assert m.tool_success_rate == 0.8


class TestPromptStrategies:
    """Prompt 策略测试."""

    def test_all_strategies_defined(self):
        strategies = list(PromptStrategy)
        assert len(strategies) == 4
        assert PromptStrategy.COMPACT in strategies
        assert PromptStrategy.STRUCTURED in strategies
        assert PromptStrategy.FEW_SHOT in strategies
        assert PromptStrategy.CHAINED in strategies

    def test_tool_signatures_compact(self):
        from mimo.adapter.prompts import TOOL_SIGNATURES_COMPACT
        assert len(TOOL_SIGNATURES_COMPACT) == 10
        assert "read_file" in TOOL_SIGNATURES_COMPACT
        assert "screenshot" in TOOL_SIGNATURES_COMPACT
        assert "visual_diff" in TOOL_SIGNATURES_COMPACT


class TestMimoSpecializedPrompts:
    """MiMo 专用 prompt 测试."""

    def test_chained_system_prompt(self):
        from mimo.adapter.prompts import MIMO_CHAINED_SYSTEM
        formatted = MIMO_CHAINED_SYSTEM.format(
            phase="understand",
            phase_instruction="分析需求",
            tool_list="read_file, grep",
        )
        assert "understand" in formatted
        assert "分析需求" in formatted
        assert "read_file, grep" in formatted
        assert "<tool_call>" in formatted

    def test_phase_instructions(self):
        from mimo.adapter.prompts import PHASE_INSTRUCTIONS
        assert len(PHASE_INSTRUCTIONS) == 3
        assert "understand" in PHASE_INSTRUCTIONS
        assert "execute" in PHASE_INSTRUCTIONS
        assert "respond" in PHASE_INSTRUCTIONS

    def test_vision_enhanced_prompt(self):
        from mimo.adapter.prompts import MIMO_VISION_ENHANCED
        assert "整体描述" in MIMO_VISION_ENHANCED
        assert "结构分析" in MIMO_VISION_ENHANCED
        assert "细节提取" in MIMO_VISION_ENHANCED
        assert "行动建议" in MIMO_VISION_ENHANCED

    def test_anti_hallucination_prompt(self):
        from mimo.adapter.prompts import MIMO_ANTI_HALLUCINATION
        assert "list_directory" in MIMO_ANTI_HALLUCINATION
        assert "find_files" in MIMO_ANTI_HALLUCINATION
        assert "grep" in MIMO_ANTI_HALLUCINATION

    def test_format_constraints(self):
        from mimo.adapter.prompts import MIMO_FORMAT_CONSTRAINTS
        assert "```" in MIMO_FORMAT_CONSTRAINTS
        assert "不要输出多个工具调用" in MIMO_FORMAT_CONSTRAINTS
