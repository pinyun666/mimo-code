"""Tool Calling 解析器 — 从 MiMo 输出中提取工具调用."""

from __future__ import annotations

import json
import re
import logging

logger = logging.getLogger(__name__)


# ── 数据结构 ─────────────────────────────────────────────

class ToolCall:
    """解析出的工具调用."""
    name: str
    params: dict[str, object]

    def __init__(self, name: str, params: dict[str, object]):
        self.name = name
        self.params = params

    def __repr__(self) -> str:
        return f"ToolCall(name={self.name!r}, params={self.params!r})"


# ── XML 格式解析 ─────────────────────────────────────────

TOOL_CALL_PATTERN = re.compile(
    r"<tool_call>\s*"
    r"<name>(.*?)</name>\s*"
    r"<params>(.*?)</params>\s*"
    r"</tool_call>",
    re.DOTALL,
)


def parse_tool_calls(text: str) -> list[ToolCall]:
    """从 LLM 输出的文本中提取 <tool_call> XML 块.

    返回解析出的工具调用列表。解析失败的块会被跳过并记录警告。
    """
    calls: list[ToolCall] = []
    for match in TOOL_CALL_PATTERN.finditer(text):
        name = match.group(1).strip()
        params_str = match.group(2).strip()

        try:
            params = json.loads(params_str)
        except json.JSONDecodeError:
            logger.warning(f"工具参数不是合法 JSON: {params_str[:100]}")
            # 尝试修复常见问题：单引号 JSON、尾逗号
            params = _try_fix_json(params_str)
            if params is None:
                continue

        if not isinstance(params, dict):
            logger.warning(f"工具参数不是 dict: {type(params)}")
            continue

        calls.append(ToolCall(name=name, params=params))

    return calls


def has_tool_call(text: str) -> bool:
    """检查文本中是否包含工具调用."""
    return bool(TOOL_CALL_PATTERN.search(text))


def extract_tool_calls_from_stream(
    buffer: str,
    *,
    force: bool = False,
) -> tuple[list[ToolCall], str]:
    """从流式累积的文本中提取工具调用.

    返回 (已完成的调用列表, 剩余未闭合的文本).
    只有检测到完整的 </tool_call> 才提取，除非 force=True.
    """
    if not force and "</tool_call>" not in buffer:
        return [], buffer

    calls = parse_tool_calls(buffer)

    # 提取剩余文本（最后一个 </tool_call> 之后的内容）
    last_end = buffer.rfind("</tool_call>")
    if last_end >= 0:
        remaining = buffer[last_end + len("</tool_call>"):]
    else:
        remaining = buffer if not calls else ""

    return calls, remaining.strip()


# ── JSON 修复 ────────────────────────────────────────────

def _try_fix_json(raw: str) -> dict[str, object] | None:
    """尝试修复常见的 JSON 格式问题."""
    fixes = [
        raw,
        raw.replace("'", '"'),                     # 单引号 → 双引号
        raw.rstrip(","),                           # 去掉尾逗号
        raw.replace("'", '"').rstrip(","),
    ]
    for fixed in fixes:
        try:
            result = json.loads(fixed)
            if isinstance(result, dict):
                return result
        except json.JSONDecodeError:
            continue
    return None
