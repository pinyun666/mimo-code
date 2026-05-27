"""代码搜索工具."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from .base import Tool, ToolResult
from ..config import settings


class GrepTool(Tool):
    name = "grep"
    description = "在代码中搜索文本/正则，类似 grep -rn"
    parameters = {
        "pattern": {"type": "str", "description": "搜索模式（正则或纯文本）", "required": True},
        "path": {"type": "str", "description": "搜索目录，默认当前项目", "required": False},
        "glob": {"type": "str", "description": "文件名过滤，如 '*.py'", "required": False},
    }

    async def execute(self, **kwargs: Any) -> ToolResult:
        pattern = kwargs["pattern"]
        search_path = Path(kwargs.get("path", "."))
        glob_filter = kwargs.get("glob")

        if not search_path.is_absolute():
            search_path = settings.workspace / search_path

        if not search_path.exists():
            return ToolResult(False, "", f"路径不存在: {search_path}")

        cmd = ["grep", "-rn", "--color=never", "-I"]
        if glob_filter:
            cmd.extend(["--include", glob_filter])
        cmd.extend([pattern, str(search_path)])

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=15,
            )
        except subprocess.TimeoutExpired:
            return ToolResult(False, "", "搜索超时")

        output = result.stdout
        lines = output.splitlines()

        if len(lines) > 200:
            output = "\n".join(lines[:200]) + f"\n... (截断，共 {len(lines)} 条匹配)"

        if not output.strip():
            return ToolResult(True, f"未找到匹配: {pattern}")

        return ToolResult(
            True,
            output,
            metadata={"match_count": len(lines)},
        )


class FindFilesTool(Tool):
    name = "find_files"
    description = "按文件名查找文件，类似 find -name"
    parameters = {
        "pattern": {"type": "str", "description": "文件名模式，如 '*.py' 或 'test'", "required": True},
        "path": {"type": "str", "description": "搜索根目录", "required": False},
    }

    async def execute(self, **kwargs: Any) -> ToolResult:
        pattern = kwargs["pattern"]
        search_path = Path(kwargs.get("path", "."))

        if not search_path.is_absolute():
            search_path = settings.workspace / search_path

        if not search_path.exists():
            return ToolResult(False, "", f"路径不存在: {search_path}")

        # 使用 name 匹配（支持 * 通配符）
        cmd = ["find", str(search_path), "-name", pattern, "-not", "-path", "*/.*"]
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=10,
            )
        except subprocess.TimeoutExpired:
            return ToolResult(False, "", "搜索超时")

        output = result.stdout.strip()
        if not output:
            return ToolResult(True, f"未找到匹配: {pattern}")

        files = [f for f in output.splitlines() if f.strip()]
        return ToolResult(
            True,
            "\n".join(files[:100]),
            metadata={"count": len(files)},
        )
