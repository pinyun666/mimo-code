"""图片预处理管道 — 加载、裁剪、缩放、压缩、编码.

支持格式: PNG, JPEG, WebP, GIF, BMP, SVG (PNG 渲染)
"""

from __future__ import annotations

import base64
import io
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PIL import Image, ImageOps

from ..config import settings

logger = logging.getLogger(__name__)


# ── 数据结构 ─────────────────────────────────────────────

@dataclass
class ProcessedImage:
    """处理后的图片."""
    # 原始信息
    original_path: Path
    original_size: tuple[int, int]  # (w, h)
    original_bytes: int

    # 处理后
    processed_size: tuple[int, int]
    processed_bytes: int
    mime_type: str
    data_url: str          # data:image/...;base64,...

    # 元数据
    was_resized: bool
    was_compressed: bool


@dataclass
class ImageBatch:
    """批量处理结果."""
    images: list[ProcessedImage]
    total_original_bytes: int
    total_processed_bytes: int
    estimated_tokens: int


# ── 主处理函数 ──────────────────────────────────────────

def process_image(
    path: str | Path,
    *,
    max_size: int | None = None,
    quality: int | None = None,
    detail: str = "auto",
) -> ProcessedImage:
    """处理单张图片：加载 → 自动旋正 → 缩放 → 压缩 → 编码.

    Args:
        path: 图片路径
        max_size: 长边最大像素（None = 从配置读取）
        quality: JPEG 压缩质量 1-100（None = 从配置读取）
        detail: "auto" | "low" | "high"

    Returns:
        ProcessedImage
    """
    max_px = max_size or settings.image_max_size
    q = quality or settings.image_quality

    path = Path(path)

    # 1. 加载
    img = Image.open(path)
    original_w, original_h = img.size
    original_bytes = path.stat().st_size

    # 2. 自动旋正（EXIF orientation）
    img = ImageOps.exif_transpose(img)

    # 3. 处理透明度（RGBA → RGB，白色背景）
    if img.mode in ("RGBA", "LA", "P"):
        if img.mode == "P":
            img = img.convert("RGBA")
        background = Image.new("RGB", img.size, (255, 255, 255))
        if img.mode == "RGBA":
            background.paste(img, mask=img.split()[3])
        img = background

    # 4. 缩放
    w, h = img.size
    was_resized = False
    if max(w, h) > max_px:
        ratio = max_px / max(w, h)
        new_w, new_h = int(w * ratio), int(h * ratio)
        img = img.resize((new_w, new_h), Image.LANCZOS)
        w, h = new_w, new_h
        was_resized = True

    # 5. 编码
    fmt = img.format or _guess_format(path)
    mime = f"image/{fmt.lower()}"
    was_compressed = False

    buf = io.BytesIO()
    if fmt.upper() in ("JPEG", "JPG"):
        img.save(buf, format="JPEG", quality=q, optimize=True)
        was_compressed = True
    elif fmt.upper() == "PNG":
        # PNG 也尝试压缩（调色板 + 优化）
        img.save(buf, format="PNG", optimize=True)
    elif fmt.upper() == "WEBP":
        img.save(buf, format="WEBP", quality=q)
        was_compressed = True
    else:
        img.save(buf, format=fmt)

    processed_bytes = buf.tell()
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    data_url = f"data:{mime};base64,{b64}"

    return ProcessedImage(
        original_path=path,
        original_size=(original_w, original_h),
        original_bytes=original_bytes,
        processed_size=(w, h),
        processed_bytes=processed_bytes,
        mime_type=mime,
        data_url=data_url,
        was_resized=was_resized,
        was_compressed=was_compressed,
    )


def process_batch(
    paths: list[str | Path],
    *,
    max_images: int | None = None,
    max_size: int | None = None,
    quality: int | None = None,
) -> ImageBatch:
    """批量处理图片.

    Args:
        paths: 图片路径列表
        max_images: 最大图片数（None = 从配置读取）
        max_size: 长边最大像素
        quality: JPEG 质量

    Returns:
        ImageBatch
    """
    max_n = max_images or settings.max_images_per_turn

    images: list[ProcessedImage] = []
    total_orig = 0
    total_proc = 0

    for i, path in enumerate(paths):
        if i >= max_n:
            logger.warning(f"图片数量超过限制 {max_n}，已截断")
            break

        try:
            processed = process_image(path, max_size=max_size, quality=quality)
            images.append(processed)
            total_orig += processed.original_bytes
            total_proc += processed.processed_bytes
        except Exception as e:
            logger.error(f"处理图片失败 {path}: {e}")
            continue

    # 估算 token
    from ..adapter.token_counter import estimate_image_tokens
    est_tokens = sum(
        estimate_image_tokens(img.processed_size[0], img.processed_size[1])
        for img in images
    )

    return ImageBatch(
        images=images,
        total_original_bytes=total_orig,
        total_processed_bytes=total_proc,
        estimated_tokens=est_tokens,
    )


def get_image_info(path: str | Path) -> dict:
    """获取图片基本信息（不编码）."""
    path = Path(path)
    img = Image.open(path)
    return {
        "path": str(path),
        "format": img.format or _guess_format(path),
        "mode": img.mode,
        "size": img.size,
        "width": img.width,
        "height": img.height,
        "file_size": path.stat().st_size,
    }


# ── 辅助 ────────────────────────────────────────────────

def _guess_format(path: Path) -> str:
    """从扩展名推测格式."""
    ext = path.suffix.lower()
    mapping = {
        ".png": "PNG",
        ".jpg": "JPEG",
        ".jpeg": "JPEG",
        ".webp": "WEBP",
        ".gif": "GIF",
        ".bmp": "BMP",
        ".tiff": "TIFF",
        ".tif": "TIFF",
        ".svg": "SVG",
    }
    return mapping.get(ext, "PNG")
