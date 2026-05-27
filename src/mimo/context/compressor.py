"""对话历史压缩器 — 对早期对话生成摘要以节省上下文."""

from ..adapter.client import Message, MiMoClient


async def compress_history(
    messages: list[Message],
    client: MiMoClient,
    keep_recent: int = 10,
) -> str:
    """压缩早期对话为摘要文本.

    Args:
        messages: 完整对话历史
        client: MiMo 客户端
        keep_recent: 保留最近 N 条消息不压缩

    Returns:
        压缩后的摘要文本（可加入 system prompt）
    """
    if len(messages) <= keep_recent:
        return ""

    to_compress = messages[:-keep_recent]

    # 构造压缩请求
    compress_prompt = """总结以下对话历史为一段简洁的摘要（中文，200 字以内）。
只保留关键信息：用户需求、已完成的步骤、重要发现、未解决的问题。"""

    compress_messages = [
        {"role": "system", "content": compress_prompt},
        {"role": "user", "content": _format_for_compression(to_compress)},
    ]

    summary = ""
    async for delta in client.chat(compress_messages, temperature=0.1, max_tokens=500):
        summary += delta

    return summary.strip()


def _format_for_compression(messages: list[Message]) -> str:
    """将消息列表格式化为压缩用的文本."""
    lines = []
    for msg in messages:
        role = msg.get("role", "?")
        content = msg.get("content", "")
        if isinstance(content, list):
            content = " ".join(
                str(p.get("text", "[图片]"))
                for p in content
                if isinstance(p, dict)
            )
        lines.append(f"[{role}]: {str(content)[:500]}")
    return "\n".join(lines)
