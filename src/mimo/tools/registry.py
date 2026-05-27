"""工具注册中心 — 管理所有可用工具，提供统一的注册/查找/执行."""

from __future__ import annotations

from typing import Any

from .base import Tool, ToolResult


class ToolRegistry:
    """工具注册中心.

    用法:
        registry = ToolRegistry()
        registry.register(ReadFileTool())
        result = await registry.execute("read_file", path="src/main.py")
    """

    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        """注册一个工具."""
        if tool.name in self._tools:
            raise ValueError(f"工具名冲突: {tool.name}")
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        """按名称查找工具."""
        return self._tools.get(name)

    def list_tools(self) -> list[Tool]:
        """返回所有已注册工具."""
        return list(self._tools.values())

    def describe_all(self) -> str:
        """生成所有工具的描述文本 (用于 system prompt)."""
        if not self._tools:
            return "（暂无可用工具）"
        return "\n".join(t.to_prompt_desc() for t in self._tools.values())

    async def execute(self, name: str, **params: Any) -> ToolResult:
        """执行一个工具.

        Args:
            name: 工具名
            **params: 工具参数

        Returns:
            ToolResult
        """
        tool = self.get(name)
        if tool is None:
            return ToolResult(
                success=False,
                output="",
                error=f"未知工具: {name}。可用工具: {', '.join(self._tools.keys())}",
            )
        try:
            return await tool.execute(**params)
        except TypeError as e:
            return ToolResult(
                success=False,
                output="",
                error=f"参数错误: {e}。正确签名: {tool.signature}",
            )
        except Exception as e:
            return ToolResult(
                success=False,
                output="",
                error=f"工具执行异常: {type(e).__name__}: {e}",
            )


# 全局单例
registry = ToolRegistry()
