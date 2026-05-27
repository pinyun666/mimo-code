"""智能缓存层 — 三层缓存提升命中率.

1. Prompt 缓存：静态提示词 + 工具定义标记为可缓存，MiMo 不会重复处理
2. 工具缓存：文件读取、目录列表、搜索结果有 TTL，避免重复 IO
3. 响应缓存：相同 prompt hash 直接返回缓存（短 TTL）
"""

from __future__ import annotations

import hashlib
import json
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class CacheEntry:
    value: object
    created_at: float = field(default_factory=time.time)
    ttl: float = 30.0

    @property
    def expired(self) -> bool:
        return time.time() - self.created_at > self.ttl


class ToolCache:
    """工具结果缓存 — 避免重复 IO."""

    def __init__(self, max_size: int = 200):
        self._cache: OrderedDict[str, CacheEntry] = OrderedDict()
        self._max_size = max_size
        self.hits: int = 0
        self.misses: int = 0

    def _key(self, tool_name: str, params: dict) -> str:
        raw = json.dumps([tool_name, params], sort_keys=True, ensure_ascii=False)
        return hashlib.md5(raw.encode()).hexdigest()

    def get(self, tool_name: str, params: dict) -> Optional[object]:
        key = self._key(tool_name, params)
        entry = self._cache.get(key)
        if entry and not entry.expired:
            self.hits += 1
            return entry.value
        self.misses += 1
        return None

    def set(self, tool_name: str, params: dict, value: object, ttl: float = 30.0) -> None:
        key = self._key(tool_name, params)
        if key in self._cache:
            del self._cache[key]
        elif len(self._cache) >= self._max_size:
            self._cache.popitem(last=False)
        self._cache[key] = CacheEntry(value=value, ttl=ttl)

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return self.hits / total if total > 0 else 0.0

    def clear(self) -> None:
        self._cache.clear()
        self.hits = 0
        self.misses = 0


class ResponseCache:
    """LLM 响应缓存 — 相同输入直接返回."""

    def __init__(self, max_size: int = 50):
        self._cache: OrderedDict[str, CacheEntry] = OrderedDict()
        self._max_size = max_size
        self.hits: int = 0
        self.misses: int = 0

    def _key(self, messages: list[dict]) -> str:
        """对消息列表做确定性 hash."""
        raw = json.dumps(
            [{"role": m.get("role"), "content": str(m.get("content", ""))[:500]}
             for m in messages[-6:]],  # 只取最近 6 条做 hash
            sort_keys=True, ensure_ascii=False,
        )
        return hashlib.md5(raw.encode()).hexdigest()

    def get(self, messages: list[dict]) -> Optional[str]:
        key = self._key(messages)
        entry = self._cache.get(key)
        if entry and not entry.expired:
            self.hits += 1
            return entry.value
        self.misses += 1
        return None

    def set(self, messages: list[dict], response: str, ttl: float = 15.0) -> None:
        key = self._key(messages)
        if key in self._cache:
            del self._cache[key]
        elif len(self._cache) >= self._max_size:
            self._cache.popitem(last=False)
        self._cache[key] = CacheEntry(value=response, ttl=ttl)

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return self.hits / total if total > 0 else 0.0

    def clear(self) -> None:
        self._cache.clear()
        self.hits = 0
        self.misses = 0


# ── Prompt 缓存标记 ──────────────────────────────────

def with_cache_control(system_prompt: str) -> dict:
    """构造带 cache_control 标记的系统消息.

    MiMo/OpenAI 兼容的 prompt caching:
    静态部分（工具定义、规则）标记为可缓存，MiMo 不会重复处理。
    """
    return {
        "role": "system",
        "content": [
            {
                "type": "text",
                "text": system_prompt,
                "cache_control": {"type": "ephemeral"},
            }
        ],
    }


# ── 全局单例 ──────────────────────────────────────

_tool_cache: Optional[ToolCache] = None
_response_cache: Optional[ResponseCache] = None


def get_tool_cache() -> ToolCache:
    global _tool_cache
    if _tool_cache is None:
        _tool_cache = ToolCache()
    return _tool_cache


def get_response_cache() -> ResponseCache:
    global _response_cache
    if _response_cache is None:
        _response_cache = ResponseCache()
    return _response_cache
