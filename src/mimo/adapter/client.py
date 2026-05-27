"""MiMo API 客户端 — 支持文本对话 + 视觉理解，基于 httpx + SSE streaming."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import AsyncIterator

import httpx

from ..config import settings

logger = logging.getLogger(__name__)


# ── 类型定义 ─────────────────────────────────────────────

type Message = dict[str, object]
"""OpenAI 兼容的消息格式:
{"role": "user", "content": "hello"}
{"role": "user", "content": [{"type": "text", ...}, {"type": "image_url", ...}]}
"""


# ── 客户端 ────────────────────────────────────────────────

class MiMoClient:
    """MiMo API 的异步 HTTP 客户端.

    同时支持:
    - 纯文本对话 (chat_model)
    - 多模态视觉理解 (vision_model, 自动路由图片消息)
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 120.0,
    ):
        self.api_key = api_key or settings.api_key
        self.base_url = (base_url or settings.base_url).rstrip("/")
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    # ── 公共 API ────────────────────────────────────────

    async def chat(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        stream: bool = True,
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> AsyncIterator[str]:
        """发送消息给 MiMo，流式返回文本增量.

        Usage:
            async for delta in client.chat(messages):
                print(delta, end="")
        """
        has_images = _messages_contain_images(messages)
        model_name = model or (settings.vision_model if has_images else settings.chat_model)

        body = {
            "model": model_name,
            "messages": messages,
            "stream": stream,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        client = await self._get_client()
        async with client.stream(
            "POST",
            f"{self.base_url}/chat/completions",
            json=body,
            headers=self._headers(),
            timeout=self.timeout,
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data = line[6:]
                    if data == "[DONE]":
                        return
                    try:
                        chunk = json.loads(data)
                        delta = chunk["choices"][0].get("delta", {})
                        content = delta.get("content", "")
                        if content:
                            yield str(content)
                    except (json.JSONDecodeError, KeyError, IndexError):
                        continue

    async def chat_complete(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> str:
        """非流式对话，返回完整回复文本."""
        has_images = _messages_contain_images(messages)
        model_name = model or (settings.vision_model if has_images else settings.chat_model)

        body = {
            "model": model_name,
            "messages": messages,
            "stream": False,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        client = await self._get_client()
        resp = await client.post(
            f"{self.base_url}/chat/completions",
            json=body,
            headers=self._headers(),
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        return str(data["choices"][0]["message"]["content"])

    async def close(self) -> None:
        """关闭底层 HTTP 客户端."""
        if self._client:
            await self._client.aclose()
            self._client = None

    # ── 内部 ────────────────────────────────────────────

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient()
        return self._client


# ── 消息构造工具 ─────────────────────────────────────────

def text_message(role: str, content: str) -> Message:
    """构造纯文本消息."""
    return {"role": role, "content": content}


def vision_message(
    role: str,
    text: str,
    image_paths: list[str | Path],
    detail: str = "auto",
) -> Message:
    """构造带图片的多模态消息 (OpenAI Vision 兼容格式).

    Args:
        role: "user" / "system" (注: system 通常不带图片)
        text: 文本 prompt
        image_paths: 图片文件路径列表
        detail: "auto" | "low" | "high"
    """
    content: list[dict[str, object]] = [
        {"type": "text", "text": text}
    ]

    for path in image_paths:
        path = Path(path)
        if not path.exists():
            logger.warning(f"图片不存在，跳过: {path}")
            continue
        data_url = _encode_image(path)
        content.append({
            "type": "image_url",
            "image_url": {
                "url": data_url,
                "detail": detail,
            },
        })

    return {"role": role, "content": content}


# ── 内部辅助 ─────────────────────────────────────────────

def _messages_contain_images(messages: list[Message]) -> bool:
    """检查消息列表中是否包含图片."""
    for msg in messages:
        content = msg.get("content")
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "image_url":
                    return True
    return False


def _encode_image(path: Path) -> str:
    """将图片编码为 data: URL 字符串.

    委托给 image_processor 模块做预处理（缩放/压缩/编码）。
    """
    from ..multimodal.image_processor import process_image
    processed = process_image(path)
    return processed.data_url
