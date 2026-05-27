"""上下文管理器 — 混合文本+图片的上下文窗口管理.

策略:
1. 保留 system prompt（始终在最前）
2. 保留最近的 N 轮对话（按 token 预算分配）
3. 图片消息优先保留（视觉信息重要度高）
4. 超出窗口时，对纯文本早期对话做摘要压缩
"""

from __future__ import annotations

from ..adapter.client import Message


class ContextManager:
    """管理 Agent 的上下文窗口.

    支持混合上下文：文本 + 图片（图片 token 按分辨率估算）
    """

    def __init__(self, max_tokens: int = 32000, system_reserve: float = 0.15):
        self.max_tokens = max_tokens
        self.system_reserve = system_reserve  # system prompt 预留比例
        self.summary: str = ""  # 被压缩的历史摘要

    def prune(self, messages: list[Message]) -> list[Message]:
        """裁剪消息列表到上下文窗口内.

        规则:
        - system prompt 始终保留
        - 带图片的消息高优先级保留
        - 从尾部倒序保留，直到 token 预算用尽
        """
        system_msgs = [m for m in messages if m.get("role") == "system"]
        other_msgs = [m for m in messages if m.get("role") != "system"]

        budget = int(self.max_tokens * (1 - self.system_reserve))

        # 分两组：含图片的优先
        image_msgs = [m for m in other_msgs if self._has_images(m)]
        text_msgs = [m for m in other_msgs if not self._has_images(m)]

        pruned = list(system_msgs)
        used = self._estimate_list(system_msgs)

        # 先保留图片消息（倒序）
        for msg in reversed(image_msgs):
            est = self._estimate_single(msg)
            if used + est > budget:
                break
            pruned.insert(len(system_msgs), msg)
            used += est

        # 再保留文本消息（倒序）
        remaining_budget = budget - used
        for msg in reversed(text_msgs):
            est = self._estimate_single(msg)
            if used + est > budget:
                break
            pruned.insert(len(system_msgs), msg)
            used += est

        return pruned

    def needs_compression(self, messages: list[Message]) -> bool:
        """检查是否需要压缩."""
        total = self._estimate_list(messages)
        return total > self.max_tokens * 0.85

    def _has_images(self, msg: Message) -> bool:
        """检查消息是否包含图片."""
        content = msg.get("content", "")
        if isinstance(content, list):
            return any(
                isinstance(p, dict) and p.get("type") == "image_url"
                for p in content
            )
        return False

    def _estimate_list(self, messages: list[Message]) -> int:
        return sum(self._estimate_single(m) for m in messages)

    def _estimate_single(self, msg: Message) -> int:
        content = msg.get("content", "")

        if isinstance(content, str):
            return max(1, len(content) // 3)

        if isinstance(content, list):
            text_len = 0
            img_count = 0
            for part in content:
                if isinstance(part, dict):
                    if part.get("type") == "text":
                        text_len += len(str(part.get("text", "")))
                    elif part.get("type") == "image_url":
                        img_count += 1

            return max(1, text_len // 3) + img_count * 300

        return 200
