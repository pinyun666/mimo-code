"""Token 计数器 — 文本 + 图片混合 token 估算.

MiMo 视觉模型 token 计算规则 (需实测验证):
- 文本: 约 1.5 字符/token (中文), 4 字符/token (英文)
- 图片: 按分辨率分档 (类似 OpenAI: low=85, high=按像素)
"""

from __future__ import annotations

from pathlib import Path

from ..config import settings


def estimate_text_tokens(text: str) -> int:
    """粗估文本 token 数.

    混合中英文估算法: 中文字符 1.5:1, 其他 4:1.
    """
    chinese_chars = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
    other_chars = len(text) - chinese_chars
    return int(chinese_chars / 1.5 + other_chars / 4)


def estimate_image_tokens(width: int, height: int, detail: str = "auto") -> int:
    """估算单张图片占用的 token 数.

    Args:
        width: 图片宽度 (px)
        height: 图片高度 (px)
        detail: "low" | "high" | "auto"

    Returns:
        估算 token 数 (参考 OpenAI 规则, MiMo 待实测)
    """
    # low detail: 固定 85 tokens
    if detail == "low":
        return 85

    # high/auto: 先缩放到 2048 短边 768, 再按 512x512 tile 计算
    max_dim = max(width, height)
    if max_dim > 2048:
        ratio = 2048 / max_dim
        width, height = int(width * ratio), int(height * ratio)

    short_side = min(width, height)
    if short_side > 768:
        ratio = 768 / short_side
        width, height = int(width * ratio), int(height * ratio)

    tiles_w = (width + 511) // 512
    tiles_h = (height + 511) // 512
    tiles = tiles_w * tiles_h

    return 85 + tiles * 170  # base + per-tile


def estimate_image_file_tokens(path: str | Path, detail: str = "auto") -> int:
    """从图片文件估算 token 占用."""
    from PIL import Image

    img = Image.open(Path(path))
    return estimate_image_tokens(img.width, img.height, detail)


def estimate_total_tokens(
    text: str,
    image_paths: list[str | Path] | None = None,
    detail: str = "auto",
) -> int:
    """估算文本 + 图片的总 token 占用."""
    total = estimate_text_tokens(text)
    if image_paths:
        for p in image_paths:
            total += estimate_image_file_tokens(p, detail)
    return total


def within_context_window(
    text: str,
    image_paths: list[str | Path] | None = None,
    *,
    margin: float = 0.2,
) -> bool:
    """检查是否在上下文窗口安全范围内.

    margin: 预留比例 (默认 20% 留给 system prompt + 工具定义 + 回复)
    """
    total = estimate_total_tokens(text, image_paths)
    limit = settings.context_window * (1 - margin)
    return total <= limit
