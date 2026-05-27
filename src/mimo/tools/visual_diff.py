"""视觉对比工具 — 截图 vs 设计稿 / 修改前 vs 修改后."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import Tool, ToolResult
from ..config import settings


class VisualDiffTool(Tool):
    name = "visual_diff"
    description = "对比两张图片的差异（UI 对比、回归测试）"
    parameters = {
        "image_a": {"type": "str", "description": "图片 A 路径（如设计稿）", "required": True},
        "image_b": {"type": "str", "description": "图片 B 路径（如截图）", "required": True},
        "threshold": {
            "type": "float",
            "description": "相似度阈值 0.0-1.0（默认 0.95）",
            "required": False,
        },
        "output_diff": {
            "type": "str",
            "description": "差异高亮图输出路径",
            "required": False,
        },
    }

    async def execute(self, **kwargs: Any) -> ToolResult:
        from ..multimodal.comparator import compare_images, compare_with_ssim

        path_a = Path(kwargs["image_a"])
        path_b = Path(kwargs["image_b"])
        threshold = float(kwargs.get("threshold", 0.95))

        if not path_a.exists():
            return ToolResult(False, "", f"图片不存在: {path_a}")
        if not path_b.exists():
            return ToolResult(False, "", f"图片不存在: {path_b}")

        output_dir = settings.workspace / ".mimo" / "diffs"
        output_dir.mkdir(parents=True, exist_ok=True)
        diff_path = kwargs.get("output_diff") or str(
            output_dir / f"diff_{path_a.stem}_vs_{path_b.stem}.png"
        )

        try:
            result = compare_images(path_a, path_b, threshold=threshold, output_diff=diff_path)
            ssim = compare_with_ssim(path_a, path_b)

            output_lines = [
                f"图片对比: {path_a.name} ↔ {path_b.name}",
                f"像素相似度: {result.similarity:.1%}",
                f"结构相似度 (SSIM): {ssim:.1%}",
                f"差异面积: {result.diff_percentage:.1f}%",
                f"尺寸一致: {'是' if result.same_dimensions else f'否 ({result.size_a} vs {result.size_b})'}",
                f"判定: {result.verdict}",
            ]

            if result.diff_image_path:
                output_lines.append(f"差异高亮图: {result.diff_image_path}")

            return ToolResult(
                success=True,
                output="\n".join(output_lines),
                metadata={
                    "similarity": result.similarity,
                    "ssim": ssim,
                    "diff_percentage": result.diff_percentage,
                    "diff_image": str(result.diff_image_path) if result.diff_image_path else None,
                },
            )
        except Exception as e:
            return ToolResult(False, "", str(e))
