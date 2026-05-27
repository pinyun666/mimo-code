"""Markdown 渲染器 — 支持代码高亮 + 图片引用."""

from __future__ import annotations

import re

from rich.console import RenderableType
from rich.markdown import Markdown
from rich.panel import Panel
from rich.syntax import Syntax
from rich.text import Text


def render_markdown(content: str) -> Markdown:
    """渲染 Markdown 文本为 Rich 可渲染对象.

    自动处理:
    - 代码块语法高亮
    - 图片路径引用
    - 表格
    """
    # 预处理：将图片路径引用转为可点击文本
    content = _preprocess_image_refs(content)
    return Markdown(content, code_theme="monokai")


def render_code_block(code: str, language: str = "") -> Syntax:
    """渲染代码块."""
    lang = language or _detect_language(code)
    return Syntax(code, lang, theme="monokai", line_numbers=True)


def render_diff(original: str, modified: str, title: str = "Diff") -> Panel:
    """渲染两段文本的差异.

    Returns:
        包含差异对比的 Rich Panel
    """
    import difflib

    diff_lines = list(difflib.unified_diff(
        original.splitlines(keepends=True),
        modified.splitlines(keepends=True),
        fromfile="原始",
        tofile="修改后",
        lineterm="",
    ))

    if not diff_lines:
        return Panel("（无变化）", title=title)

    text = Text()
    for line in diff_lines:
        if line.startswith("+"):
            text.append(line + "\n", style="green")
        elif line.startswith("-"):
            text.append(line + "\n", style="red")
        elif line.startswith("@@"):
            text.append(line + "\n", style="cyan")
        else:
            text.append(line + "\n", style="dim")

    return Panel(text, title=title)


def render_tool_call(name: str, params: dict) -> str:
    """格式化工具调用为可读字符串."""
    short_params = ", ".join(
        f"{k}={repr(v)[:40]}" for k, v in params.items()
    )
    return f"🔧 {name}({short_params})"


def render_tool_result(success: bool, output: str) -> str:
    """格式化工具调用结果."""
    icon = "✅" if success else "❌"
    short = output[:200].replace("\n", " ")
    return f"{icon} {short}"


def render_image_info(path: str, width: int = 0, height: int = 0) -> str:
    """格式化图片信息."""
    size_str = f"{width}×{height}" if width and height else "?"
    return f"📸 {path} ({size_str})"


# ── 内部 ────────────────────────────────────────────────

def _preprocess_image_refs(content: str) -> str:
    """将图片路径引用转为可点击的 Markdown 链接."""
    # 匹配常见图片路径模式
    img_pattern = re.compile(
        r'(?:📸|🖼️|图片[：:])\s*([^\s\n]+\.(?:png|jpg|jpeg|gif|webp|svg|bmp))',
        re.IGNORECASE,
    )

    def _replace(match):
        path = match.group(1)
        return f"📸 [{path}](file://{path})"

    return img_pattern.sub(_replace, content)


def _detect_language(code: str) -> str:
    """根据代码内容推测语言."""
    first_line = code.strip().split("\n")[0] if code.strip() else ""

    if first_line.startswith("import ") or first_line.startswith("from "):
        return "python"
    if first_line.startswith("const ") or first_line.startswith("import ") or "=>" in first_line:
        return "javascript"
    if first_line.startswith("fn ") or first_line.startswith("use "):
        return "rust"
    if first_line.startswith("func ") or first_line.startswith("package "):
        return "go"
    if "<" in first_line and ">" in first_line:
        return "html"
    if "{" in first_line and ":" in first_line:
        return "css"

    return "text"
