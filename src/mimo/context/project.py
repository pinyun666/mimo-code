"""项目上下文 — 分析工作目录结构，生成项目概览."""

from __future__ import annotations

from pathlib import Path


def scan_project(root: Path | None = None, max_depth: int = 2) -> str:
    """扫描项目目录结构，返回格式化文本.

    Args:
        root: 项目根目录
        max_depth: 最大深度

    Returns:
        项目目录树文本
    """
    from ..config import settings

    root = root or settings.workspace
    if not root.is_dir():
        return f"（目录不存在: {root}）"

    lines = [f"# 项目: {root.name}", f"路径: {root.resolve()}", ""]

    # 忽略目录
    ignores = {
        ".git", "__pycache__", ".venv", "node_modules",
        ".mypy_cache", ".pytest_cache", "dist", "build",
        ".next", ".nuxt", "target", "coverage", ".cache",
    }

    def _walk(path: Path, depth: int, prefix: str = ""):
        if depth > max_depth:
            return
        try:
            entries = sorted(path.iterdir())
        except PermissionError:
            return

        dirs = [e for e in entries if e.is_dir() and e.name not in ignores]
        files = [e for e in entries if e.is_file()]

        for i, entry in enumerate(dirs + files[:20]):
            is_last = i == len(dirs) + min(len(files), 20) - 1
            connector = "└── " if is_last else "├── "
            name = entry.name + ("/" if entry.is_dir() else "")
            lines.append(f"{prefix}{connector}{name}")

            if entry.is_dir():
                ext_prefix = "    " if is_last else "│   "
                _walk(entry, depth + 1, prefix + ext_prefix)

        if len(files) > 20:
            lines.append(f"{prefix}└── ... ({len(files) - 20} more files)")

    _walk(root, 0)
    return "\n".join(lines)
