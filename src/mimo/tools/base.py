"""工具基类 — 所有工具继承此基类."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolResult:
    """工具执行结果."""
    success: bool
    output: str
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class Tool(ABC):
    """工具抽象基类."""

    # 子类必须定义
    name: str = ""
    description: str = ""  # 一句话描述（用于工具列表）

    @property
    def signature(self) -> str:
        """工具签名: name(param1, param2, ...) — 用于 prompt 中的工具描述."""
        params = getattr(self, "parameters", {})
        param_strs = []
        for p_name, p_info in params.items():
            required = "" if p_info.get("required", True) else "?"
            param_strs.append(f"{p_name}{required}: {p_info.get('type', 'str')}")
        return f"{self.name}({', '.join(param_strs)})"

    @abstractmethod
    async def execute(self, **kwargs: Any) -> ToolResult:
        """执行工具."""
        ...

    def to_prompt_desc(self) -> str:
        """生成工具描述文本（用于 system prompt）."""
        params = getattr(self, "parameters", {})
        param_lines = "\n".join(
            f"    - {k}: {v.get('description', v.get('type', 'str'))}"
            for k, v in params.items()
        )
        return f"- **{self.name}**: {self.description}\n  参数:\n{param_lines if param_lines else '    无'}"
