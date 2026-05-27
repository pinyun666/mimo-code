"""MiMo API 连通性测试 — 快速验证 API Key 和地址是否正确."""

import asyncio
import sys
from pathlib import Path

# 加载 .env
from dotenv import load_dotenv
load_dotenv()

from mimo.config import settings
from mimo.adapter.client import MiMoClient, text_message


async def test_connection():
    print(f"📍 API 地址: {settings.base_url}")
    print(f"🔑 API Key:  {settings.api_key[:20]}...{'[未配置]' if not settings.api_key else ''}")
    print(f"🤖 对话模型: {settings.chat_model}")
    print(f"👁️  视觉模型: {settings.vision_model}")
    print()

    if not settings.api_key:
        print("❌ 未配置 API Key！请先运行 mimo 进入配置页，或在 .env 中设置 MIMO_API_KEY")
        return

    client = MiMoClient(timeout=10.0)  # 10 秒超时
    try:
        print("📡 测试连接中...")
        msg = text_message("user", "你好，请回复'连接成功'")
        response = await client.chat_complete(
            [msg],
            max_tokens=50,
            temperature=0.1,
        )
        print(f"✅ API 连通！回复: {response}")
    except Exception as e:
        print(f"❌ 连接失败: {type(e).__name__}: {e}")
        print()
        print("常见原因:")
        print("  1. API Key 错误或过期")
        print("  2. 地址不对（检查 MIMO_BASE_URL）")
        print("  3. 模型名不对（检查 MIMO_CHAT_MODEL）")
        print("  4. 网络不通或需要代理")
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(test_connection())
