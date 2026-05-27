"""任务规划器 — 多模态感知版.

支持:
- 纯文本任务分解
- 图片+文本混合任务分解（先描述图片再规划）
- 已有上下文的增量规划（追问场景）
"""

from ..adapter.client import Message


async def plan_task(
    user_message: str,
    history: list[Message],
    client,
    *,
    has_images: bool = False,
) -> str:
    """分析用户意图，返回执行计划.

    Args:
        user_message: 用户最新输入
        history: 对话历史
        client: MiMo 客户端
        has_images: 是否包含图片（影响规划策略）

    Returns:
        2-3 句话的执行计划
    """
    if has_images:
        prompt = (
            "用户发送了图片。请：\n"
            "1. 先简短描述图片中你看到的内容\n"
            "2. 再给出 1-2 句话的执行计划\n"
            "不要调用工具。"
        )
    else:
        prompt = "给出 1-2 句话的执行计划。不要调用工具。"

    plan_messages = list(history[-4:]) + [
        {"role": "user", "content": prompt},
    ]

    plan_text = ""
    try:
        async for delta in client.chat(
            plan_messages,
            temperature=0.2,
            max_tokens=400,
        ):
            plan_text += delta
    except Exception:
        pass

    return plan_text.strip()


async def plan_with_vision(
    image_paths: list[str],
    task: str,
    client,
) -> str:
    """专门针对图片任务的深度规划.

    适用场景: 用户发送了一张设计稿说"实现这个页面"

    Returns:
        详细的步骤分解（可包含工具调用建议）
    """
    from ..multimodal.image_processor import process_batch

    batch = process_batch(image_paths, max_images=3)
    data_urls = [img.data_url for img in batch.images]

    content: list[dict[str, object]] = [
        {
            "type": "text",
            "text": (
                f"任务: {task}\n\n"
                "请详细分析图片，然后给出分步执行计划：\n"
                "1. 图片内容描述（UI结构/代码逻辑/错误信息）\n"
                "2. 需要的文件和工具\n"
                "3. 分步骤执行计划"
            ),
        }
    ]
    for url in data_urls:
        content.append({
            "type": "image_url",
            "image_url": {"url": url, "detail": "auto"},
        })

    messages = [{"role": "user", "content": content}]

    plan_text = ""
    try:
        async for delta in client.chat(messages, temperature=0.2, max_tokens=600):
            plan_text += delta
    except Exception:
        pass

    return plan_text.strip()
