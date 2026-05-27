"""对话面板 — 流式 Markdown 渲染."""

from __future__ import annotations

from rich.markdown import Markdown
from textual.containers import VerticalScroll
from textual.widgets import Static


class ChatPanel(VerticalScroll):
    """对话历史面板."""

    DEFAULT_CSS = """
    ChatPanel {
        padding: 0;
        overflow-y: auto;
    }
    ChatPanel .msg-user {
        color: #569cd6;
        padding: 1 1 0 1;
    }
    ChatPanel .msg-assistant {
        color: $text;
        padding: 1 1 0 1;
    }
    ChatPanel .msg-system {
        color: $text-muted;
        text-style: italic;
        padding: 0 1;
    }
    ChatPanel .msg-tool {
        color: #ce9178;
        padding: 0 1;
    }
    ChatPanel .msg-error {
        color: #f44747;
        padding: 0 1;
    }
    ChatPanel .welcome {
        color: $text-muted;
        text-align: center;
        padding: 2;
    }
    """

    def __init__(self):
        super().__init__()
        self._streaming_target: Static | None = None
        self._streaming_text: str = ""

    def on_mount(self) -> None:
        self.mount(Static(
            "🚀 [bold cyan]MiMo Code[/] — 多模态编程助手\n"
            "[dim]Ctrl+D 退出 | /help 命令[/]",
            classes="welcome",
        ))

    def add_user_message(self, text: str) -> None:
        self.mount(Static(f"▸ {text}", classes="msg-user"))
        self._scroll()

    def add_assistant_message(self, text: str) -> None:
        self._streaming_target = Static(text, classes="msg-assistant")
        self._streaming_text = text
        self.mount(self._streaming_target)
        self._scroll()

    def add_stream_chunk(self, chunk: str) -> None:
        """流式追加文本."""
        self._streaming_text += chunk
        if self._streaming_target:
            self._streaming_target.update(self._streaming_text)

    def end_stream(self) -> None:
        """流式结束."""
        self._streaming_target = None
        self._streaming_text = ""
        self._scroll()

    def add_tool_result(self, tool_name: str, success: bool, output: str) -> None:
        icon = "✅" if success else "❌"
        short = output[:200].replace("\n", " ")
        self.mount(Static(f"{icon} [{tool_name}] {short}", classes="msg-tool"))
        self._scroll()

    def add_system_message(self, text: str) -> None:
        self.mount(Static(text, classes="msg-system"))
        self._scroll()

    def add_error(self, text: str) -> None:
        self.mount(Static(f"❌ {text}", classes="msg-error"))
        self._scroll()

    def clear(self) -> None:
        for child in list(self.children):
            child.remove()
        self._streaming_target = None

    def _scroll(self) -> None:
        self.scroll_end(animate=False)
