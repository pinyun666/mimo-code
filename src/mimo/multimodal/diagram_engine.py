"""图表生成引擎 — Mermaid/Graphviz 代码 → PNG/SVG 渲染.

依赖（按需安装其中之一）:
- mermaid-cli: npm install -g @mermaid-js/mermaid-cli
- playwright: pip install playwright && playwright install chromium
"""

from __future__ import annotations

import asyncio
import logging
import tempfile
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


# ── 图表类型 ────────────────────────────────────────────

DIAGRAM_TYPES = {
    "graph TD": "flowchart_top_down",
    "graph LR": "flowchart_left_right",
    "graph TB": "flowchart_top_bottom",
    "graph RL": "flowchart_right_left",
    "sequenceDiagram": "sequence",
    "classDiagram": "class",
    "erDiagram": "er",
    "stateDiagram": "state",
    "gantt": "gantt",
    "pie": "pie",
    "gitGraph": "git",
    "mindmap": "mindmap",
    "timeline": "timeline",
}


# ── 渲染结果 ────────────────────────────────────────────

class DiagramResult:
    """图表渲染结果."""
    path: Path
    format: str
    mermaid_code: str

    def __init__(self, path: Path, fmt: str, mermaid_code: str):
        self.path = path
        self.format = fmt
        self.mermaid_code = mermaid_code

    def __repr__(self) -> str:
        return f"Diagram({self.path.name}, {self.format})"


# ── 主接口 ──────────────────────────────────────────────

async def render_mermaid(
    code: str,
    *,
    output_path: str | Path | None = None,
    format: str = "png",
    theme: str = "default",
    width: int | None = None,
    height: int | None = None,
    background: str = "white",
) -> DiagramResult:
    """将 Mermaid 代码渲染为图片.

    Args:
        code: Mermaid.js 代码（不含 ```mermaid 标记）
        output_path: 输出路径（None = 临时文件）
        format: "png" | "svg" | "pdf"
        theme: "default" | "forest" | "dark" | "neutral"
        width: 宽度（px）
        height: 高度（px）
        background: 背景色

    Returns:
        DiagramResult
    """
    clean_code = _clean_mermaid_code(code)

    if output_path:
        out = Path(output_path)
    else:
        out = Path(tempfile.gettempdir()) / f"diagram_{_short_hash(clean_code)}.{format}"

    out.parent.mkdir(parents=True, exist_ok=True)

    # 策略 1: mermaid-cli (mmdc)
    result = await _render_with_mmdc(clean_code, out, format, theme, width, height, background)
    if result:
        return result

    # 策略 2: Playwright + mermaid.js
    result = await _render_with_playwright(clean_code, out, format, theme, width, height, background)
    if result:
        return result

    # 全部失败 → 保存源码
    mermaid_path = out.with_suffix(".mmd")
    mermaid_path.write_text(clean_code, encoding="utf-8")
    raise RuntimeError(
        f"Mermaid 渲染失败，源码已保存至 {mermaid_path}。"
        f"请安装 mermaid-cli (npm i -g @mermaid-js/mermaid-cli) 或 playwright。"
    )


async def render_plantuml(
    code: str,
    *,
    output_path: str | Path | None = None,
    format: str = "png",
) -> DiagramResult:
    """将 PlantUML 代码渲染为图片."""
    clean = code.strip()
    if not clean.startswith("@startuml"):
        clean = f"@startuml\n{clean}\n@enduml"

    out = Path(output_path) if output_path else Path(tempfile.gettempdir()) / f"plantuml_{_short_hash(clean)}.{format}"
    out.parent.mkdir(parents=True, exist_ok=True)

    # 尝试 plantuml jar 或在线服务
    plantuml_url = "https://www.plantuml.com/plantuml"
    import httpx
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{plantuml_url}/{format}/",
                content=clean.encode("utf-8"),
                timeout=30,
            )
            resp.raise_for_status()
            out.write_bytes(resp.content)
            return DiagramResult(out, format, clean)
    except Exception as e:
        raise RuntimeError(f"PlantUML 渲染失败: {e}")


# ── 渲染引擎实现 ────────────────────────────────────────

async def _render_with_mmdc(
    code: str,
    output: Path,
    fmt: str,
    theme: str,
    width: int | None,
    height: int | None,
    background: str,
) -> Optional[DiagramResult]:
    """使用 mermaid-cli 渲染."""
    try:
        # 写临时 mermaid 文件
        mmd_path = output.with_suffix(".mmd")
        mmd_path.write_text(code, encoding="utf-8")

        cmd = [
            "mmdc",
            "-i", str(mmd_path),
            "-o", str(output),
            "-t", theme,
            "-b", background,
        ]
        if width:
            cmd.extend(["-w", str(width)])
        if height:
            cmd.extend(["-H", str(height)])

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)

        if proc.returncode == 0 and output.exists():
            # 清理临时文件
            mmd_path.unlink(missing_ok=True)
            return DiagramResult(output, fmt, code)

        logger.warning(f"mmdc 失败: {stderr.decode()[:200]}")
        mmd_path.unlink(missing_ok=True)
        return None

    except FileNotFoundError:
        logger.info("mermaid-cli 未安装")
        return None
    except Exception as e:
        logger.warning(f"mmdc 渲染异常: {e}")
        return None


async def _render_with_playwright(
    code: str,
    output: Path,
    fmt: str,
    theme: str,
    width: int | None,
    height: int | None,
    background: str,
) -> Optional[DiagramResult]:
    """使用 Playwright + mermaid.js 渲染."""
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        logger.info("playwright 未安装")
        return None

    html = _mermaid_html(code, theme, background, width, height)

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            page = await browser.new_page()
            await page.set_content(html)

            # 等待 Mermaid 渲染完成
            await page.wait_for_selector("svg", timeout=10000)
            await asyncio.sleep(0.5)

            svg_element = await page.query_selector("svg")
            if not svg_element:
                await browser.close()
                return None

            if fmt == "svg":
                svg_content = await page.inner_html("body")
                output.write_text(svg_content, encoding="utf-8")
            else:
                await page.screenshot(path=str(output), full_page=True)

            await browser.close()
            return DiagramResult(output, fmt, code)

    except Exception as e:
        logger.warning(f"Playwright 渲染异常: {e}")
        return None


# ── 辅助 ────────────────────────────────────────────────

def _clean_mermaid_code(code: str) -> str:
    """清理 Mermaid 代码：移除 markdown 代码块标记."""
    code = code.strip()
    # 移除 ```mermaid ... ``` 包裹
    if code.startswith("```mermaid"):
        code = code[10:]
    elif code.startswith("```"):
        code = code[3:]
    if code.endswith("```"):
        code = code[:-3]
    return code.strip()


def _mermaid_html(
    code: str,
    theme: str,
    background: str,
    width: int | None,
    height: int | None,
) -> str:
    """生成包含 Mermaid 渲染的 HTML 页面."""
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>
<script>
mermaid.initialize({{ startOnLoad: true, theme: '{theme}' }});
</script>
<style>
body {{ background: {background}; margin: 0; padding: 16px; }}
</style>
</head>
<body>
<div class="mermaid">
{code}
</div>
</body>
</html>"""


def _short_hash(s: str) -> str:
    """短哈希，用于文件名."""
    import hashlib
    return hashlib.md5(s.encode()).hexdigest()[:8]
