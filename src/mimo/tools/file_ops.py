"""文件操作工具."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import Tool, ToolResult
from ..config import settings


class ReadFileTool(Tool):
    name = "read_file"
    description = "读取文件内容"
    parameters = {
        "path": {"type": "str", "description": "文件路径（相对或绝对）", "required": True},
    }

    async def execute(self, **kwargs: Any) -> ToolResult:
        path = Path(kwargs["path"])
        if not path.is_absolute():
            path = settings.workspace / path

        try:
            content = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return ToolResult(False, "", f"文件不存在: {path}")
        except UnicodeDecodeError:
            return ToolResult(False, "", f"文件不是文本格式: {path}")
        except Exception as e:
            return ToolResult(False, "", str(e))

        # 超长文件截断
        lines = content.splitlines()
        if len(lines) > 500:
            truncated = "\n".join(lines[:500])
            return ToolResult(
                True,
                truncated,
                metadata={"total_lines": len(lines), "truncated": True},
            )
        return ToolResult(True, content, metadata={"total_lines": len(lines)})


class WriteFileTool(Tool):
    name = "write_file"
    description = "创建或覆盖文件"
    parameters = {
        "path": {"type": "str", "description": "文件路径", "required": True},
        "content": {"type": "str", "description": "文件内容", "required": True},
    }

    async def execute(self, **kwargs: Any) -> ToolResult:
        path = Path(kwargs["path"])
        content = kwargs["content"]

        if not path.is_absolute():
            path = settings.workspace / path

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            return ToolResult(True, f"已写入 {path} ({len(content)} 字符)")
        except Exception as e:
            return ToolResult(False, "", str(e))


class EditFileTool(Tool):
    name = "edit_file"
    description = "用 SEARCH/REPLACE 模式编辑文件"
    parameters = {
        "path": {"type": "str", "description": "文件路径", "required": True},
        "search": {"type": "str", "description": "要替换的精确文本", "required": True},
        "replace": {"type": "str", "description": "替换后的文本", "required": True},
    }

    async def execute(self, **kwargs: Any) -> ToolResult:
        path = Path(kwargs["path"])
        search = kwargs["search"]
        replace = kwargs["replace"]

        if not path.is_absolute():
            path = settings.workspace / path

        try:
            original = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return ToolResult(False, "", f"文件不存在: {path}")

        if search not in original:
            return ToolResult(False, "", "SEARCH 文本在文件中未找到")

        if original.count(search) > 1:
            # 显示上下文让用户确认
            idx = original.index(search)
            start = max(0, idx - 80)
            end = min(len(original), idx + len(search) + 80)
            context = original[start:end]
            return ToolResult(
                False,
                "",
                f"SEARCH 文本匹配了 {original.count(search)} 处，需要更精确的上下文。"
                f"第一个匹配位置: ...{context}...",
            )

        new_content = original.replace(search, replace, 1)
        path.write_text(new_content, encoding="utf-8")
        return ToolResult(True, f"已编辑 {path}（1 处替换）")


class ListDirectoryTool(Tool):
    name = "list_directory"
    description = "列出目录内容"
    parameters = {
        "path": {"type": "str", "description": "目录路径，默认当前目录", "required": False},
    }

    async def execute(self, **kwargs: Any) -> ToolResult:
        path = Path(kwargs.get("path", "."))
        if not path.is_absolute():
            path = settings.workspace / path

        if not path.is_dir():
            return ToolResult(False, "", f"不是目录: {path}")

        entries = []
        for entry in sorted(path.iterdir()):
            suffix = "/" if entry.is_dir() else ""
            entries.append(f"  {entry.name}{suffix}")

        return ToolResult(
            True,
            f"{path}/\n" + "\n".join(entries) if entries else f"{path}/ (空目录)",
            metadata={"count": len(entries)},
        )
