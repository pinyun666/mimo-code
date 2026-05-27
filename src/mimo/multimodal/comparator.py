"""图片对比引擎 — 结构相似度 (SSIM) + 像素级差异检测.

用于:
- UI 截图 vs 设计稿对比
- 代码修改前后视觉差异
- 回归测试截图对比
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PIL import Image, ImageChops, ImageStat


# ── 结果类型 ────────────────────────────────────────────

@dataclass
class DiffResult:
    """图片对比结果."""
    # 相似度 (0.0 ~ 1.0, 1.0 = 完全相同)
    similarity: float

    # 差异百分比
    diff_percentage: float

    # 差异图片路径（高亮差异区域）
    diff_image_path: Optional[Path]

    # 两张图的尺寸
    size_a: tuple[int, int]
    size_b: tuple[int, int]

    # 是否尺寸一致
    same_dimensions: bool

    # 人类可读的判定
    verdict: str


# ── 主接口 ──────────────────────────────────────────────

def compare_images(
    path_a: str | Path,
    path_b: str | Path,
    *,
    threshold: float = 0.95,
    output_diff: str | Path | None = None,
) -> DiffResult:
    """对比两张图片.

    Args:
        path_a: 图片 A（如设计稿）
        path_b: 图片 B（如截图）
        threshold: 相似度阈值 (>threshold = 通过)
        output_diff: 差异高亮图输出路径

    Returns:
        DiffResult
    """
    img_a = Image.open(Path(path_a)).convert("RGB")
    img_b = Image.open(Path(path_b)).convert("RGB")

    size_a = img_a.size
    size_b = img_b.size
    same_dims = size_a == size_b

    # 1. 如果尺寸不同，先缩放到一致
    if not same_dims:
        img_b = img_b.resize(size_a, Image.LANCZOS)

    # 2. 像素级差异
    diff_img = ImageChops.difference(img_a, img_b)
    stat = ImageStat.Stat(diff_img)

    # 每个通道的平均差异归一化到 [0,1]
    max_diff = 255.0
    mean_diff = sum(stat.mean) / (3 * max_diff)
    similarity = 1.0 - mean_diff
    diff_pct = mean_diff * 100

    # 3. 生成差异高亮图
    diff_path = None
    if output_diff:
        highlighted = _highlight_diff(img_a, img_b, diff_img)
        out = Path(output_diff)
        highlighted.save(str(out))
        diff_path = out

    # 4. 判定
    if similarity >= 0.99:
        verdict = "✅ 几乎完全相同"
    elif similarity >= threshold:
        verdict = f"⚠️ 基本一致（相似度 {similarity:.1%}，通过阈值 {threshold:.0%}）"
    elif similarity >= 0.80:
        verdict = f"🔶 存在明显差异（相似度 {similarity:.1%}），建议检查"
    else:
        verdict = f"🔴 差异很大（相似度 {similarity:.1%}），可能不是同一页面"

    return DiffResult(
        similarity=similarity,
        diff_percentage=diff_pct,
        diff_image_path=diff_path,
        size_a=size_a,
        size_b=size_b,
        same_dimensions=same_dims,
        verdict=verdict,
    )


def compare_with_ssim(
    path_a: str | Path,
    path_b: str | Path,
) -> float:
    """结构相似度 (SSIM) 简化实现.

    Returns:
        0.0 ~ 1.0 的相似度分数
    """
    img_a = Image.open(Path(path_a)).convert("L")  # 灰度
    img_b = Image.open(Path(path_b)).convert("L")

    if img_a.size != img_b.size:
        img_b = img_b.resize(img_a.size, Image.LANCZOS)

    # 简化 SSIM: 分块对比
    block_size = 8
    w, h = img_a.size
    scores = []

    for y in range(0, h - block_size, block_size):
        for x in range(0, w - block_size, block_size):
            block_a = img_a.crop((x, y, x + block_size, y + block_size))
            block_b = img_b.crop((x, y, x + block_size, y + block_size))

            stat_a = ImageStat.Stat(block_a)
            stat_b = ImageStat.Stat(block_b)

            mean_a, mean_b = stat_a.mean[0], stat_b.mean[0]

            if mean_a < 5 and mean_b < 5:  # 两个块都接近纯黑
                scores.append(1.0)
                continue

            # MSE 归一化
            diff_block = ImageChops.difference(block_a, block_b)
            stat_diff = ImageStat.Stat(diff_block)
            mse = stat_diff.mean[0] / 255.0
            scores.append(1.0 - mse)

    return sum(scores) / len(scores) if scores else 1.0


# ── 辅助 ────────────────────────────────────────────────

def _highlight_diff(
    img_a: Image.Image,
    img_b: Image.Image,
    diff_img: Image.Image,
) -> Image.Image:
    """生成差异高亮图: 差异区域用红色标记."""
    # 创建差异遮罩
    diff_gray = diff_img.convert("L")
    threshold = 30  # 差异阈值
    mask = diff_gray.point(lambda p: 255 if p > threshold else 0)

    # 合成: 原图 A 上叠加红色差异区域
    result = img_a.copy()
    red_overlay = Image.new("RGBA", img_a.size, (255, 0, 0, 128))
    result = result.convert("RGBA")
    result.paste(red_overlay, mask=mask)

    return result


def quick_compare(
    path_a: str | Path,
    path_b: str | Path,
) -> str:
    """快速对比并返回人类可读结果."""
    result = compare_images(path_a, path_b)
    lines = [
        f"图片对比: {Path(path_a).name} ↔ {Path(path_b).name}",
        f"相似度: {result.similarity:.1%}",
        f"差异: {result.diff_percentage:.1f}%",
        f"尺寸: {result.size_a} vs {result.size_b} {'(一致)' if result.same_dimensions else '(不同)'}",
        result.verdict,
    ]
    if result.diff_image_path:
        lines.append(f"差异图: {result.diff_image_path}")
    return "\n".join(lines)
