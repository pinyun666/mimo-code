"""会话状态机 — 管理 Agent 的对话历史和状态."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from ..adapter.client import Message


class AgentPhase(Enum):
    """Agent 当前所处的阶段."""
    UNDERSTAND = "understand"   # 理解用户意图
    EXECUTE = "execute"         # 执行工具调用
    RESPOND = "respond"         # 生成最终回复


@dataclass
class SessionState:
    """一次会话的完整状态."""

    # 对话历史
    messages: list[Message] = field(default_factory=list)

    # 当前阶段
    phase: AgentPhase = AgentPhase.UNDERSTAND

    # 工具调用计数（防止无限循环）
    tool_call_count: int = 0
    max_tool_calls: int = 20

    # 上下文窗口
    estimated_tokens: int = 0
    max_context_tokens: int = 32000

    # 当前任务
    current_task: str = ""

    # 工具执行结果缓存
    tool_results: list[str] = field(default_factory=list)

    def add_message(self, msg: Message) -> None:
        """添加一条消息到历史."""
        self.messages.append(msg)

    def add_user_message(self, content: str | list[dict]) -> None:
        """添加用户消息."""
        self.messages.append({"role": "user", "content": content})

    def add_assistant_message(self, content: str) -> None:
        """添加助手消息."""
        self.messages.append({"role": "assistant", "content": content})

    def add_system_message(self, content: str) -> None:
        """添加系统消息."""
        self.messages.append({"role": "system", "content": content})

    def is_tool_call_exhausted(self) -> bool:
        """是否超出工具调用上限."""
        return self.tool_call_count >= self.max_tool_calls

    def reset_for_new_task(self, task: str) -> None:
        """重置状态（保留系统 prompt），准备新任务."""
        system_msgs = [m for m in self.messages if m.get("role") == "system"]
        self.messages = system_msgs
        self.phase = AgentPhase.UNDERSTAND
        self.tool_call_count = 0
        self.current_task = task
        self.tool_results = []
