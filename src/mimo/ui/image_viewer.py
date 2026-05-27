"""终端内联图片展示 — 支持 iTerm2 / Kitty / 降级方案.

协议支持优先级:
1. iTerm2 inline image protocol — 最广泛 (iTerm2, WezTerm, ghostty)
2. Kitty graphics protocol — Kitty 用户
3. 降级: 显示路径 + 自动打开系统查看器
"""

from __future__ import annotations

import base64
import os
import platform
import subprocess
import sys
from pathlib import Path


# ── 终端能力检测 ────────────────────────────────────────

def detect_terminal() -> str:
    """检测当前终端类型.

    Returns:
        "iterm2" | "kitty" | "wezterm" | "ghostty" | "windows_terminal" | "unknown"
    """
    term = os.environ.get("TERM", "")
    term_program = os.environ.get("TERM_PROGRAM", "")

    if term_program == "iTerm.app":
        return "iterm2"
    if term_program == "WezTerm":
        return "wezterm"
    if term_program == "ghostty":
        return "ghostty"
    if os.environ.get("KITTY_WINDOW_ID"):
        return "kitty"
    if os.environ.get("WT_SESSION"):
        return "windows_terminal"
    if "kitty" in term.lower():
        return "kitty"

    return "unknown"


def supports_inline_images() -> bool:
    """当前终端是否支持内联图片."""
    return detect_terminal() in ("iterm2", "wezterm", "ghostty", "kitty")


# ── iTerm2 协议 ─────────────────────────────────────────

def _iterm2_display(
    data: bytes,
    *,
    width: int | str = "auto",
    height: int | str = "auto",
    preserve_aspect_ratio: bool = True,
    alt_text: str = "",
) -> str:
    """iTerm2 inline image protocol.

    https://iterm2.com/documentation-images.html

    返回可打印到终端的转义序列字符串。
    """
    b64 = base64.b64encode(data).decode("ascii")

    params = []
    if width != "auto":
        params.append(f"width={width}")
    if height != "auto":
        params.append(f"height={height}")
    if preserve_aspect_ratio:
        params.append("preserveAspectRatio=1")
    if alt_text:
        import re
        safe_name = re.sub(r'[^a-zA-Z0-9]', '_', alt_text)
        params.append(f"name={base64.b64encode(safe_name.encode()).decode('ascii')}")
    params.append("inline=1")

    ctrl = ";".join(params)
    return f"\033]1337;File={ctrl}:{b64}\a"


# ── Kitty 协议 ──────────────────────────────────────────

def _kitty_display(
    data: bytes,
    *,
    width: int | None = None,
    height: int | None = None,
) -> str:
    """Kitty graphics protocol.

    https://sw.kovidgoyal.net/kitty/graphics-protocol/

    返回可打印到终端的转义序列字符串。
    """
    b64 = base64.b64encode(data).decode("ascii")

    # 分块传输（Kitty 限制单块 4096 字节 base64）
    chunk_size = 4096
    chunks = [b64[i:i+chunk_size] for i in range(0, len(b64), chunk_size)]

    result = []
    for i, chunk in enumerate(chunks):
        params = [f"a=T", f"s={width or 0}", f"v={height or 0}"]
        if i == 0:
            params.append(f"m=1")  # 传输开始
        else:
            params.append(f"m=0")  # 续传

        if i == len(chunks) - 1:
            params.append(f"m=0")  # 最后一个 chunk

        ctrl = ",".join(params)
        result.append(f"\033_G{ctrl};{chunk}\033\\")

    # 结束传输
    result.append("\033_Ga=d,m=0;\033\\")

    return "".join(result)


# ── 公共 API ────────────────────────────────────────────

def display_image(
    path: str | Path,
    *,
    width: int | str = "auto",
    height: int | str = "auto",
    alt_text: str = "",
) -> str:
    """在终端中显示图片，返回转义序列字符串.

    用法:
        from rich.console import Console
        console = Console()
        console.print(display_image("screenshot.png"))

    Args:
        path: 图片文件路径
        width: 显示宽度（px 或 "auto"）
        height: 显示高度（px 或 "auto"）
        alt_text: 替代文本

    Returns:
        终端转义序列字符串
    """
    path = Path(path)

    if not path.exists():
        return f"[图片不存在: {path}]"

    data = path.read_bytes()
    term = detect_terminal()

    if term in ("iterm2", "wezterm", "ghostty"):
        return _iterm2_display(
            data,
            width=width,
            height=height,
            alt_text=alt_text or path.name,
        )

    if term == "kitty":
        try:
            from PIL import Image
            img = Image.open(path)
            return _kitty_display(data, width=img.width, height=img.height)
        except Exception:
            pass

    # 降级: 显示路径
    return _fallback_display(path)


def display_image_from_bytes(
    data: bytes,
    *,
    width: int | str = "auto",
    height: int | str = "auto",
    alt_text: str = "image",
) -> str:
    """从字节数据显示图片."""
    term = detect_terminal()

    if term in ("iterm2", "wezterm", "ghostty"):
        return _iterm2_display(data, width=width, height=height, alt_text=alt_text)

    if term == "kitty":
        return _kitty_display(data, width=None, height=None)

    return f"📸 [{alt_text}] ({len(data)} bytes)"


def display_image_file(path: str | Path) -> None:
    """降级方案：用系统默认程序打开图片."""
    path = Path(path)
    if not path.exists():
        print(f"图片不存在: {path}")
        return

    system = platform.system()
    try:
        if system == "Darwin":
            subprocess.run(["open", str(path)], check=False)
        elif system == "Windows":
            os.startfile(str(path))
        else:
            subprocess.run(["xdg-open", str(path)], check=False)
    except Exception:
        print(f"📸 图片已保存: {path}")


def _fallback_display(path: Path) -> str:
    """降级显示方案."""
    from PIL import Image

    try:
        img = Image.open(path)
        size_str = f"{img.width}x{img.height}"
        fmt = img.format or "?"
    except Exception:
        size_str = "?"
        fmt = "?"

    return f"📸 [{path.name}] ({fmt} {size_str}, {path.stat().st_size:,} bytes) — 终端不支持内联图片"


# ── 便捷函数 ────────────────────────────────────────────

def print_image_info(path: str | Path) -> str:
    """打印图片详细信息."""
    from ..multimodal.image_processor import get_image_info

    info = get_image_info(path)
    return (
        f"📸 {info['path']}\n"
        f"   格式: {info['format']} | 模式: {info['mode']}\n"
        f"   尺寸: {info['width']}×{info['height']}\n"
        f"   文件: {info['file_size']:,} bytes"
    )
