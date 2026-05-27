"""MiMo 专项优化器 — 基于模型特性的 Prompt 调优、错误恢复、性能分析.

MoE (Mixture of Experts) 模型特性:
1. 稀疏激活: 每个 token 只激活部分专家，长上下文中注意力可能发散
2. 指令遵循: MoE 对 prompt 格式敏感，需要清晰的边界标记
3. 多模态: Vision encoder 有最优分辨率区间，需针对性调整
4. 输出一致性: 需要更强的格式约束防止输出漂移
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


# ── 优化配置 ────────────────────────────────────────────

class PromptStrategy(Enum):
    """Prompt 策略."""
    COMPACT = "compact"       # 精简版（<500 tokens system prompt）
    STRUCTURED = "structured" # 结构化（XML 标签分隔）
    FEW_SHOT = "few_shot"     # 示例驱动（每个工具 1 个示例）
    CHAINED = "chained"       # 链式（分阶段 prompt）


@dataclass
class MiMoOptimizationProfile:
    """MiMo 模型优化配置档案.

    这些值基于 MoE 模型通用特性预设，接入真实 API 后需根据实测调整。
    """

    # Prompt 策略
    prompt_strategy: PromptStrategy = PromptStrategy.CHAINED
    system_prompt_max_tokens: int = 500
    tool_description_style: str = "compact"  # compact | full | signature_only

    # 上下文
    context_window: int = 32000
    effective_context: int = 24000      # 实际可用（扣除 system + 预留）
    context_compression_threshold: float = 0.75  # 超过此比例触发压缩
    max_images_in_context: int = 3      # 上下文中最多保留的图片引用

    # 视觉
    vision_max_resolution: int = 1568   # 长边最大像素
    vision_preferred_detail: str = "auto"
    vision_compression_quality: int = 85

    # 工具调用
    tool_call_format: str = "xml"       # xml | json | function_call
    max_tool_calls_per_turn: int = 20
    tool_result_max_chars: int = 2000   # 单次工具结果截断长度

    # 错误恢复
    max_retries: int = 2
    retry_temperature_boost: float = 0.1  # 重试时提升 temperature
    format_fix_enabled: bool = True       # 自动修复 JSON/XML 格式

    # 性能
    temperature: float = 0.3
    max_output_tokens: int = 4096
    streaming_enabled: bool = True


# 默认优化档案
DEFAULT_PROFILE = MiMoOptimizationProfile()

# 不同场景的预设
PROFILES = {
    "coding": MiMoOptimizationProfile(
        prompt_strategy=PromptStrategy.FEW_SHOT,
        temperature=0.2,
        max_output_tokens=4096,
    ),
    "vision": MiMoOptimizationProfile(
        prompt_strategy=PromptStrategy.STRUCTURED,
        vision_max_resolution=1568,
        max_images_in_context=5,
        temperature=0.3,
    ),
    "chat": MiMoOptimizationProfile(
        prompt_strategy=PromptStrategy.COMPACT,
        temperature=0.5,
        max_output_tokens=2048,
    ),
    "planning": MiMoOptimizationProfile(
        prompt_strategy=PromptStrategy.COMPACT,
        temperature=0.1,
        max_output_tokens=600,
    ),
}


# ── 敏感词管理 ──────────────────────────────────────────

# MiMo 可能误解的措辞 → 替换建议
# （需根据实测持续更新）
SENSITIVE_PHRASES: dict[str, str] = {
    # 过度自信的措辞可能让 MoE 跳过工具调用
    "你一定知道": "请查找",
    "你应该知道": "请确认",
    "直接告诉我": "请查找并告诉我",
    "不需要查": "如已知晓可跳过搜索",
    # 模糊指令
    "随便看看": "列出并描述",
    "搞一下": "实现以下需求",
    "改改": "修改为以下内容",
    # 歧义消除
    "上面的": "前述的",
    "那个": "该",
}


def sanitize_prompt(text: str) -> str:
    """清理 prompt 中的敏感措辞."""
    result = text
    for phrase, replacement in SENSITIVE_PHRASES.items():
        if phrase in result:
            logger.debug(f"敏感词替换: '{phrase}' → '{replacement}'")
            result = result.replace(phrase, replacement)
    return result


# ── 错误恢复策略 ────────────────────────────────────────

class ErrorCategory(Enum):
    """错误分类."""
    FORMAT = "format"           # 输出格式错误
    TOOL_NOT_FOUND = "tool"     # 工具不存在
    PARAM_INVALID = "param"     # 参数错误
    TIMEOUT = "timeout"         # 超时
    HALLUCINATION = "hallucination"  # 幻觉（引用了不存在的文件/函数）
    CONTEXT_OVERFLOW = "context"     # 上下文溢出


@dataclass
class ErrorRecoveryAction:
    """错误恢复动作."""
    category: ErrorCategory
    retry_message: str          # 发送给 LLM 的修正提示
    adjust_temperature: float = 0.0  # temperature 调整
    truncate_context: bool = False   # 是否压缩上下文
    suggest_alternative: bool = False


RECOVERY_STRATEGIES: dict[ErrorCategory, ErrorRecoveryAction] = {
    ErrorCategory.FORMAT: ErrorRecoveryAction(
        category=ErrorCategory.FORMAT,
        retry_message=(
            "你的上一次输出格式不正确。请严格按照 <tool_call> XML 格式输出工具调用：\n"
            "<tool_call>\n<name>工具名</name>\n<params>{\"参数\": \"值\"}</params>\n</tool_call>\n"
            "JSON 参数请使用双引号。"
        ),
        adjust_temperature=0.1,
    ),
    ErrorCategory.TOOL_NOT_FOUND: ErrorRecoveryAction(
        category=ErrorCategory.TOOL_NOT_FOUND,
        retry_message=(
            "工具 '{tool_name}' 不存在。可用工具: {available_tools}。"
            "请选择合适的工具重试。"
        ),
        suggest_alternative=True,
    ),
    ErrorCategory.PARAM_INVALID: ErrorRecoveryAction(
        category=ErrorCategory.PARAM_INVALID,
        retry_message=(
            "工具 '{tool_name}' 的参数有误: {error}。"
            "正确签名: {signature}。请修正参数后重试。"
        ),
        adjust_temperature=0.05,
    ),
    ErrorCategory.TIMEOUT: ErrorRecoveryAction(
        category=ErrorCategory.TIMEOUT,
        retry_message=(
            "上一次操作超时。请尝试：\n"
            "1. 缩小搜索范围\n"
            "2. 使用更精确的文件路径\n"
            "3. 分批处理大量数据"
        ),
        truncate_context=True,
    ),
    ErrorCategory.HALLUCINATION: ErrorRecoveryAction(
        category=ErrorCategory.HALLUCINATION,
        retry_message=(
            "你引用了一个不存在的文件/函数: '{reference}'。"
            "请先使用工具搜索确认其存在，不要假设文件/函数存在。"
        ),
        adjust_temperature=0.0,  # 降低 temperature 减少幻觉
    ),
    ErrorCategory.CONTEXT_OVERFLOW: ErrorRecoveryAction(
        category=ErrorCategory.CONTEXT_OVERFLOW,
        retry_message=(
            "上下文已接近上限。请基于已有信息直接给出答案，"
            "避免不必要的工具调用。"
        ),
        truncate_context=True,
    ),
}


def get_recovery_action(
    category: ErrorCategory,
    **kwargs: str,
) -> ErrorRecoveryAction:
    """获取错误恢复动作，支持参数替换."""
    action = RECOVERY_STRATEGIES[category]
    formatted_msg = action.retry_message

    for key, value in kwargs.items():
        formatted_msg = formatted_msg.replace(f"{{{key}}}", value)

    return ErrorRecoveryAction(
        category=action.category,
        retry_message=formatted_msg,
        adjust_temperature=action.adjust_temperature,
        truncate_context=action.truncate_context,
        suggest_alternative=action.suggest_alternative,
    )


# ── 性能追踪 ────────────────────────────────────────────

@dataclass
class TurnMetrics:
    """单轮对话的性能指标."""
    turn_number: int
    input_tokens: int = 0
    output_tokens: int = 0
    tool_calls: int = 0
    tool_successes: int = 0
    tool_failures: int = 0
    latency_ms: float = 0.0
    errors: list[str] = field(default_factory=list)

    @property
    def tool_success_rate(self) -> float:
        if self.tool_calls == 0:
            return 1.0
        return self.tool_successes / self.tool_calls

    @property
    def efficiency_score(self) -> float:
        """效率评分：成功工具调用 / 总 token 消耗."""
        if self.input_tokens + self.output_tokens == 0:
            return 0.0
        return self.tool_successes / (self.input_tokens + self.output_tokens) * 1000


class PerformanceTracker:
    """对话性能追踪器."""

    def __init__(self):
        self.metrics: list[TurnMetrics] = []
        self.current_turn = 0

    def start_turn(self) -> None:
        self.current_turn += 1

    def record(self, metrics: TurnMetrics) -> None:
        self.metrics.append(metrics)

    def summary(self) -> str:
        """生成性能摘要."""
        if not self.metrics:
            return "暂无数据"

        total_turns = len(self.metrics)
        total_tools = sum(m.tool_calls for m in self.metrics)
        total_errors = sum(len(m.errors) for m in self.metrics)
        avg_latency = sum(m.latency_ms for m in self.metrics) / total_turns
        success_rate = (
            sum(m.tool_successes for m in self.metrics) /
            max(1, sum(m.tool_calls for m in self.metrics))
        )

        return (
            f"📊 性能摘要 ({total_turns} 轮)\n"
            f"   工具调用: {total_tools} (成功率 {success_rate:.0%})\n"
            f"   错误数: {total_errors}\n"
            f"   平均延迟: {avg_latency:.0f}ms"
        )
