"""视觉管道适配器 — MiMo Vision API 专用预处理 + 消息构造."""

from __future__ import annotations

from pathlib import Path

from ..config import settings
from ..multimodal.image_processor import process_image, process_batch


def prepare_vision_message(
    text: str,
    image_paths: list[str | Path],
    detail: str = "auto",
) -> dict[str, object]:
    """构造 MiMo Vision API 兼容的多模态消息.

    流程:
    1. 批量预处理图片（缩放 + 编码）
    2. 构造 OpenAI Vision 兼容的消息格式
    """
    from .client import vision_message
    return vision_message("user", text, image_paths, detail)


def prepare_vision_context(
    text: str,
    image_paths: list[str | Path],
    *,
    max_size: int | None = None,
    quality: int | None = None,
    detail: str = "auto",
) -> tuple[str, list[str]]:
    """准备视觉上下文：返回 (文本, [data_url 列表]).

    相比 prepare_vision_message，这个返回更底层的数据，方便直接拼到 API 调用中。
    """
    batch = process_batch(image_paths, max_size=max_size, quality=quality)
    data_urls = [img.data_url for img in batch.images]
    return text, data_urls


def batch_images(
    paths: list[str | Path],
    max_images: int | None = None,
) -> list[Path]:
    """对图片列表去重、排序、截断.

    Args:
        paths: 图片路径列表
        max_images: 每轮最大图片数（None = 从配置读取）

    Returns:
        处理后的 Path 列表
    """
    max_n = max_images or settings.max_images_per_turn

    seen: set[str] = set()
    result: list[Path] = []
    for p in paths:
        path = Path(p)
        resolved = str(path.resolve())
        if resolved not in seen and path.exists():
            seen.add(resolved)
            result.append(path)

    if len(result) > max_n:
        from logging import getLogger
        getLogger(__name__).warning(
            f"图片数量 {len(result)} 超过限制 {max_n}，截断"
        )
        result = result[:max_n]

    return result


def estimate_vision_tokens(
    image_paths: list[str | Path],
    text: str = "",
    detail: str = "auto",
) -> int:
    """估算多模态消息的总 token 占用."""
    from ..adapter.token_counter import estimate_text_tokens, estimate_image_file_tokens

    total = estimate_text_tokens(text)
    for p in image_paths:
        total += estimate_image_file_tokens(p, detail)
    return total
