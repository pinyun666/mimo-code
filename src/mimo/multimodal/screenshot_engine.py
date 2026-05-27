"""跨平台截图引擎 — 支持全屏、区域、窗口截图.

平台支持:
- Windows: PIL.ImageGrab
- macOS: screencapture 命令
- Linux: gnome-screenshot / import (ImageMagick) / scrot
"""

from __future__ import annotations

import asyncio
import logging
import platform
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Optional

from PIL import Image

from ..config import settings

logger = logging.getLogger(__name__)


# ── 截图结果 ────────────────────────────────────────────

class ScreenshotResult:
    """截图结果."""
    path: Path
    image: Image.Image
    timestamp: datetime

    def __init__(self, path: Path, image: Image.Image):
        self.path = path
        self.image = image
        self.timestamp = datetime.now()

    @property
    def size(self) -> tuple[int, int]:
        return self.image.size

    def __repr__(self) -> str:
        return f"Screenshot({self.path.name}, {self.size[0]}x{self.size[1]})"


# ── 主接口 ──────────────────────────────────────────────

async def capture_fullscreen(
    output_dir: str | Path | None = None,
) -> ScreenshotResult:
    """全屏截图."""
    system = platform.system()

    if system == "Windows":
        return await _capture_windows(None, output_dir)
    elif system == "Darwin":
        return await _capture_macos(None, output_dir)
    else:
        return await _capture_linux(None, output_dir)


async def capture_region(
    x: int, y: int, width: int, height: int,
    output_dir: str | Path | None = None,
) -> ScreenshotResult:
    """区域截图."""
    system = platform.system()

    if system == "Windows":
        return await _capture_windows((x, y, x + width, y + height), output_dir)
    elif system == "Darwin":
        return await _capture_macos((x, y, width, height), output_dir)
    else:
        return await _capture_linux((x, y, width, height), output_dir)


async def capture_active_window(
    output_dir: str | Path | None = None,
) -> ScreenshotResult:
    """截取当前活动窗口 — macOS only，其他平台降级为全屏."""
    system = platform.system()

    if system == "Darwin":
        output_dir = Path(output_dir) if output_dir else Path(tempfile.gettempdir())
        output_dir.mkdir(parents=True, exist_ok=True)
        path = output_dir / f"screenshot_window_{_timestamp()}.png"

        proc = await asyncio.create_subprocess_exec(
            "screencapture", "-w", "-x", str(path),
        )
        await proc.wait()

        img = Image.open(path)
        return ScreenshotResult(path, img)

    # 降级: 全屏
    logger.warning("活动窗口截图仅支持 macOS，降级为全屏截图")
    return await capture_fullscreen(output_dir)


# ── 平台实现 ────────────────────────────────────────────

async def _capture_windows(
    bbox: Optional[tuple[int, int, int, int]],
    output_dir: str | Path | None,
) -> ScreenshotResult:
    """Windows: 使用 PIL.ImageGrab."""
    from PIL import ImageGrab

    output_dir = Path(output_dir) if output_dir else Path(tempfile.gettempdir())
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"screenshot_{_timestamp()}.png"

    # ImageGrab 是同步的，在 asyncio 中直接调用
    loop = asyncio.get_event_loop()
    img = await loop.run_in_executor(None, lambda: ImageGrab.grab(bbox=bbox))
    img.save(str(path), "PNG")

    return ScreenshotResult(path, img)


async def _capture_macos(
    region: Optional[tuple[int, int, int, int]],
    output_dir: str | Path | None,
) -> ScreenshotResult:
    """macOS: 使用 screencapture 命令."""
    output_dir = Path(output_dir) if output_dir else Path(tempfile.gettempdir())
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"screenshot_{_timestamp()}.png"

    cmd = ["screencapture", "-x"]  # -x: 无声音

    if region:
        x, y, w, h = region
        cmd.extend(["-R", f"{x},{y},{w},{h}"])

    cmd.append(str(path))

    proc = await asyncio.create_subprocess_exec(*cmd)
    await proc.wait()

    img = Image.open(path)
    return ScreenshotResult(path, img)


async def _capture_linux(
    region: Optional[tuple[int, int, int, int]],
    output_dir: str | Path | None,
) -> ScreenshotResult:
    """Linux: 尝试多种截图工具."""
    output_dir = Path(output_dir) if output_dir else Path(tempfile.gettempdir())
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"screenshot_{_timestamp()}.png"

    # 尝试 gnome-screenshot
    for tool_cmd in [
        ["gnome-screenshot", "-f", str(path)],
        ["import", str(path)],                    # ImageMagick
        ["scrot", str(path)],                     # scrot
        ["xwd", "-root", "-out", str(path)],      # xwd (备选)
    ]:
        try:
            proc = await asyncio.create_subprocess_exec(*tool_cmd)
            await proc.wait()
            if path.exists() and path.stat().st_size > 0:
                img = Image.open(path)
                return ScreenshotResult(path, img)
        except FileNotFoundError:
            continue
        except Exception:
            continue

    # 所有工具都不行，用 PIL 的 ImageGrab（可能不支持 Linux）
    try:
        from PIL import ImageGrab
        loop = asyncio.get_event_loop()
        img = await loop.run_in_executor(None, ImageGrab.grab)
        img.save(str(path), "PNG")
        return ScreenshotResult(path, img)
    except Exception:
        raise RuntimeError(
            "Linux 截图失败。请安装 gnome-screenshot, scrot, 或 ImageMagick。"
        )


# ── 辅助 ────────────────────────────────────────────────

def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
