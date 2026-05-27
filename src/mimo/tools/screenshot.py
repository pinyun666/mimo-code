"""截图捕获工具."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import Tool, ToolResult
from ..config import settings


class ScreenshotTool(Tool):
    name = "screenshot"
    description = "截取屏幕截图（全屏、区域或活动窗口）"
    parameters = {
        "mode": {
            "type": "str",
            "description": "截图模式: 'fullscreen' | 'region' | 'window'",
            "required": False,
        },
        "x": {"type": "int", "description": "区域截图: X 坐标", "required": False},
        "y": {"type": "int", "description": "区域截图: Y 坐标", "required": False},
        "width": {"type": "int", "description": "区域截图: 宽度", "required": False},
        "height": {"type": "int", "description": "区域截图: 高度", "required": False},
    }

    async def execute(self, **kwargs: Any) -> ToolResult:
        from ..multimodal.screenshot_engine import (
            capture_fullscreen,
            capture_region,
            capture_active_window,
        )

        mode = kwargs.get("mode", "fullscreen")

        output_dir = settings.workspace / ".mimo" / "screenshots"
        output_dir.mkdir(parents=True, exist_ok=True)

        try:
            if mode == "region":
                x = kwargs.get("x", 0)
                y = kwargs.get("y", 0)
                w = kwargs.get("width", 800)
                h = kwargs.get("height", 600)
                result = await capture_region(x, y, w, h, output_dir)
            elif mode == "window":
                result = await capture_active_window(output_dir)
            else:
                result = await capture_fullscreen(output_dir)

            return ToolResult(
                success=True,
                output=f"截图已保存: {result.path}\n尺寸: {result.size[0]}×{result.size[1]}",
                metadata={
                    "path": str(result.path),
                    "width": result.size[0],
                    "height": result.size[1],
                },
            )
        except Exception as e:
            return ToolResult(False, "", str(e))
