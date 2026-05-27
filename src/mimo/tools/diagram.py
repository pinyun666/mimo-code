"""图表生成工具 — Mermaid/PlantUML 代码 → 渲染图片."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import Tool, ToolResult
from ..config import settings


class DiagramTool(Tool):
    name = "generate_diagram"
    description = "将 Mermaid/PlantUML 代码渲染为图片（架构图、流程图、时序图等）"
    parameters = {
        "code": {
            "type": "str",
            "description": "Mermaid.js 代码（不含 ```mermaid 标记）",
            "required": True,
        },
        "type": {
            "type": "str",
            "description": "图表类型: 'mermaid' | 'plantuml'",
            "required": False,
        },
        "format": {
            "type": "str",
            "description": "输出格式: 'png' | 'svg'",
            "required": False,
        },
        "theme": {
            "type": "str",
            "description": "Mermaid 主题: 'default' | 'forest' | 'dark' | 'neutral'",
            "required": False,
        },
    }

    async def execute(self, **kwargs: Any) -> ToolResult:
        from ..multimodal.diagram_engine import render_mermaid, render_plantuml

        code = kwargs["code"]
        diagram_type = kwargs.get("type", "mermaid")
        fmt = kwargs.get("format", "png")
        theme = kwargs.get("theme", "default")

        output_dir = settings.workspace / ".mimo" / "diagrams"
        output_dir.mkdir(parents=True, exist_ok=True)

        import hashlib
        name_hash = hashlib.md5(code.encode()).hexdigest()[:8]
        output_path = output_dir / f"diagram_{name_hash}.{fmt}"

        try:
            if diagram_type == "plantuml":
                result = await render_plantuml(code, output_path=output_path, format=fmt)
            else:
                result = await render_mermaid(
                    code,
                    output_path=output_path,
                    format=fmt,
                    theme=theme,
                )

            return ToolResult(
                success=True,
                output=f"图表已生成: {result.path}",
                metadata={
                    "path": str(result.path),
                    "format": result.format,
                    "code": result.mermaid_code,
                },
            )
        except Exception as e:
            return ToolResult(False, "", str(e))
