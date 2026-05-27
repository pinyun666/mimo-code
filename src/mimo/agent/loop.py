"""Agent 主循环 — 计划审批 + Todo 追踪 + 编辑审查."""

from __future__ import annotations

import difflib
import logging
from typing import AsyncIterator

from .state import AgentPhase, SessionState
from ..adapter.client import MiMoClient, Message
from ..adapter.prompts import SYSTEM_PROMPT_WITH_TOOLS
from ..adapter.cache import get_tool_cache, get_response_cache, with_cache_control
from ..adapter.tool_parser import (
    ToolCall,
    extract_tool_calls_from_stream,
    has_tool_call,
)
from ..tools.registry import registry

logger = logging.getLogger(__name__)


class AgentLoop:
    """MiMo Code Agent 主循环 — 计划审批 + 编辑审查版."""

    def __init__(self, client: MiMoClient, state: SessionState | None = None):
        self.client = client
        self.state = state or SessionState()
        self._pending_images: list[str] = []
        self._plan_approved = False
        self._todos: list[dict] = []
        self._on_todo_update = None  # callback for TUI

    def set_todo_callback(self, cb) -> None:
        self._on_todo_update = cb

    # ── 公共 API ────────────────────────────────────────

    async def run(
        self,
        user_input: str,
        image_paths: list[str] | None = None,
    ) -> AsyncIterator[str]:
        self.state.reset_for_new_task(user_input)
        self._pending_images = []
        self._plan_approved = False

        if image_paths:
            from ..multimodal.image_processor import process_batch
            from ..adapter.client import vision_message
            batch = process_batch(image_paths)
            content: list[dict] = [{"type": "text", "text": user_input}]
            for img in batch.images:
                content.append({"type": "image_url", "image_url": {"url": img.data_url, "detail": "auto"}})
            self.state.add_message({"role": "user", "content": content})
            yield f"🖼️ 已加载 {len(batch.images)} 张图片\n"
        else:
            self.state.add_message({"role": "user", "content": user_input})

        self.state.phase = AgentPhase.EXECUTE
        async for chunk in self._execute_loop():
            yield chunk

    # ── 执行循环 ────────────────────────────────────────

    async def _execute_loop(self) -> AsyncIterator[str]:
        max_iterations = self.state.max_tool_calls
        iteration = 0

        while iteration < max_iterations:
            iteration += 1
            self.state.tool_call_count += 1
            llm_messages = self._build_llm_messages()
            full_response = ""

            # 响应缓存检查
            resp_cache = get_response_cache()
            cached = resp_cache.get(llm_messages)
            if cached:
                yield cached
                self.state.add_assistant_message(cached)
                return

            try:
                async for delta in self.client.chat(llm_messages):
                    full_response += delta
                    if "<tool_call>" in full_response and "</tool_call>" in full_response:
                        break
                    if "<tool_call>" not in full_response:
                        yield delta
            except Exception as e:
                yield f"\n❌ {e}\n"
                return

            # 解析工具调用
            if has_tool_call(full_response):
                calls, _ = extract_tool_calls_from_stream(full_response, force=True)
                if calls:
                    text_before = full_response.split("<tool_call>")[0].strip()
                    if text_before:
                        yield "\n" + text_before

                    # 多工具调用先展示计划
                    if len(calls) > 1 and not self._plan_approved:
                        yield "\n📋 **执行计划:**\n"
                        for i, c in enumerate(calls):
                            yield f"  {i+1}. {c.name}({c.params})\n"
                        yield "\n（自动执行中...）\n"
                        self._plan_approved = True
                        if self._on_todo_update:
                            todos = [{"content": f"{c.name} {list(c.params.values())[:1]}", "status": "pending"} for c in calls]
                            self._todos = todos
                            self._on_todo_update(todos)

                    for i, call in enumerate(calls):
                        if self._todos and i < len(self._todos):
                            self._todos[i]["status"] = "in_progress"
                            if self._on_todo_update:
                                self._on_todo_update(self._todos)

                        yield f"\n🔧 {call.name} "

                        if call.name == "edit_file":
                            result, diff_text = await self._execute_tool_with_diff(call)
                            yield result + "\n"
                            if diff_text:
                                yield f"```diff\n{diff_text}\n```\n"
                        else:
                            result = await self._execute_tool_simple(call)
                            yield result + "\n"

                        if self._todos and i < len(self._todos):
                            self._todos[i]["status"] = "completed"
                            if self._on_todo_update:
                                self._on_todo_update(self._todos)

                    continue
                else:
                    yield full_response
                    self.state.add_assistant_message(full_response)
                    return
            else:
                self.state.add_assistant_message(full_response)
                resp_cache.set(llm_messages, full_response)
                return

        yield "\n⚠️ 已达最大工具调用次数\n"

    # ── 工具执行 ────────────────────────────────────────

    async def _execute_tool_simple(self, call: ToolCall) -> str:
        # 工具缓存：读文件、列目录、搜索等可缓存
        tool_cache = get_tool_cache()
        cacheable = call.name in ("read_file", "list_directory", "grep", "find_files")
        if cacheable:
            cached = tool_cache.get(call.name, call.params)
            if cached:
                self.state.add_message({"role": "user", "content": f"工具 {call.name} 返回(缓存):\n{cached}"})
                display = str(cached)[:300] + ("..." if len(str(cached)) > 300 else "")
                return f"✅(缓存) {display}"

        result = await registry.execute(call.name, **call.params)
        if cacheable and result.success:
            tool_cache.set(call.name, call.params, result.output, ttl=30.0)
        if result.success:
            full = result.output[:4000]
            self.state.add_message({"role": "user", "content": f"工具 {call.name}({call.params}) 返回:\n{full}"})
            display = result.output[:300] + ("..." if len(result.output) > 300 else "")
            return f"✅ {display}"
        else:
            self.state.add_message({"role": "user", "content": f"工具 {call.name} 失败: {result.error}"})
            return f"❌ {result.error}"

    async def _execute_tool_with_diff(self, call: ToolCall) -> tuple[str, str]:
        """执行编辑工具，返回 (显示文本, diff文本)."""
        result = await registry.execute(call.name, **call.params)
        if result.success:
            full = result.output[:4000]
            self.state.add_message({"role": "user", "content": f"工具 {call.name}({call.params}) 返回:\n{full}"})

            # 生成 diff
            diff_text = ""
            search = str(call.params.get("search", ""))
            replace = str(call.params.get("replace", ""))
            if search and replace:
                diff_lines = list(difflib.unified_diff(
                    search.splitlines(keepends=True),
                    replace.splitlines(keepends=True),
                    fromfile="原始", tofile="修改后", lineterm="",
                ))
                diff_text = "".join(diff_lines[:30])

            return f"✅ 已编辑", diff_text
        else:
            self.state.add_message({"role": "user", "content": f"工具 {call.name} 失败: {result.error}"})
            return f"❌ {result.error}", ""

    # ── 消息构造 ────────────────────────────────────────

    def _build_llm_messages(self) -> list[Message]:
        system_prompt = SYSTEM_PROMPT_WITH_TOOLS.replace("{tool_descriptions}", registry.describe_all())
        # 用 cache_control 标记系统提示为可缓存（静态部分 MiMo 不重复处理）
        messages: list[Message] = [with_cache_control(system_prompt)]
        recent = self.state.messages[-30:]
        total_est = len(system_prompt) // 3
        for msg in reversed(recent):
            if total_est + self._estimate_msg_tokens(msg) > self.state.max_context_tokens * 0.8:
                break
            messages.insert(1, msg)
            total_est += self._estimate_msg_tokens(msg)
        return messages

    def _estimate_msg_tokens(self, msg: Message) -> int:
        content = msg.get("content", "")
        if isinstance(content, str):
            return max(1, len(content) // 3)
        if isinstance(content, list):
            text = " ".join(str(p.get("text", "")) for p in content if isinstance(p, dict) and p.get("type") == "text")
            imgs = sum(1 for p in content if isinstance(p, dict) and p.get("type") == "image_url")
            return max(1, len(text) // 3) + imgs * 300
        return 200
