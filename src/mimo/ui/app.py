"""MiMo Code TUI — 三栏布局：文件树 + 对话 + Todo."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal
from textual.widgets import Header, Input, Static, LoadingIndicator

from .chat import ChatPanel
from .file_tree import FileTree
from .todo_panel import TodoPanel
from .setup import SetupScreen, is_configured

logger = logging.getLogger(__name__)


class MimoApp(App):
    """MiMo Code 主应用."""

    TITLE = "MiMo Code"
    SUB_TITLE = "多模态终端编程 Agent"

    CSS = """
    #main-area {
        height: 1fr;
    }
    #input-area {
        height: auto;
        padding: 0 1 1 1;
        border-top: solid $primary-background;
    }
    #status-bar {
        height: 1;
        padding: 0 1;
        background: $panel;
        color: $text-muted;
    }
    #loading {
        height: 1;
    }
    Input {
        border: solid $accent;
    }
    Input:focus {
        border: solid $accent;
    }
    """

    BINDINGS = [
        Binding("ctrl+d", "quit", "退出"),
        Binding("ctrl+l", "clear", "清除对话"),
        Binding("ctrl+s", "save_session", "保存会话"),
        Binding("escape", "focus_input", "聚焦输入"),
    ]

    def __init__(self, agent_loop=None, image_paths: list[str] | None = None):
        super().__init__()
        self._agent_loop = agent_loop
        self._initial_images = image_paths or []
        self._pending_image: str | None = None
        self._is_processing = False

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="main-area"):
            yield FileTree()
            yield ChatPanel()
            yield TodoPanel()
        with Container(id="input-area"):
            yield LoadingIndicator(id="loading")
            yield Input(placeholder="输入问题或指令... 拖入图片路径或 /image 加载", id="user-input")
        yield Static("Ctrl+D 退出 | Ctrl+L 清除 | Ctrl+S 保存 | /image 图片 | /help 帮助", id="status-bar")

    def on_mount(self) -> None:
        self._loading = self.query_one("#loading", LoadingIndicator)
        self._loading.display = False
        self.run_worker(self._check_first_run())

    async def _check_first_run(self) -> None:
        await asyncio.sleep(0.5)
        if not is_configured():
            configured = await self.push_screen_wait(SetupScreen())
            chat = self.query_one(ChatPanel)
            if configured:
                from ..config import reload_config
                reload_config()
                from ..adapter.client import MiMoClient
                from ..agent.loop import AgentLoop
                from ..agent.state import SessionState
                self._agent_loop = AgentLoop(MiMoClient(), SessionState())
                chat.add_system_message("✅ API Key 已配置，可以开始了！")
            else:
                chat.add_system_message("⚠️ 未配置 API Key，输入 /setup 配置。")
        self.set_focus(self.query_one("#user-input", Input))

    # ── 输入处理 ────────────────────────────────────────

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        user_input = event.value.strip()
        if not user_input:
            return
        event.input.value = ""

        if user_input.startswith("/"):
            await self._handle_command(user_input)
            return

        image_paths = self._extract_image_paths(user_input)
        if self._pending_image and self._pending_image not in image_paths:
            image_paths.append(self._pending_image)
        self._pending_image = None
        clean_input = self._clean_input(user_input, image_paths)

        chat = self.query_one(ChatPanel)
        if image_paths:
            img_info = ", ".join(Path(p).name for p in image_paths)
            chat.add_user_message(f"{clean_input}\n[dim]📸 {img_info}[/]")
        else:
            chat.add_user_message(clean_input)

        await self._run_agent(clean_input, image_paths, chat)

    async def _run_agent(self, user_input: str, image_paths: list[str], chat: ChatPanel) -> None:
        if self._agent_loop is None:
            chat.add_error("Agent 未初始化")
            return

        # 连接 Todo 面板
        todo_panel = self.query_one(TodoPanel)
        self._agent_loop.set_todo_callback(lambda items: todo_panel.set_todos(items))

        self._is_processing = True
        self._loading.display = True
        chat.add_assistant_message("⏳")

        try:
            async for chunk in self._agent_loop.run(user_input, image_paths if image_paths else None):
                chat.add_stream_chunk(chunk)
                await asyncio.sleep(0)
            chat.end_stream()
        except Exception as e:
            logger.exception("Agent 执行失败")
            chat.add_error(str(e))
        finally:
            self._is_processing = False
            self._loading.display = False
            self.set_focus(self.query_one("#user-input", Input))

    # ── 命令 ────────────────────────────────────────────

    async def _handle_command(self, cmd: str) -> None:
        parts = cmd.split()
        action = parts[0].lower()
        chat = self.query_one(ChatPanel)

        if action in ("/exit", "/quit"):
            self._save_session()
            self.exit()
        elif action == "/setup":
            self._show_setup()
        elif action == "/help":
            chat.add_system_message("""**命令**
`/help` `/setup` `/clear` `/tools` `/project`
`/image <路径>` — 加载图片
`/save` — 保存会话 `/load` — 恢复会话
`/exit` — 退出""")
        elif action == "/clear":
            chat.clear()
            chat.on_mount()
            self.query_one(TodoPanel).set_todos([])
        elif action == "/tools":
            from ..tools.registry import registry
            chat.add_system_message(f"🔧 工具:\n{registry.describe_all()}")
        elif action == "/project":
            from ..context.project import scan_project
            chat.add_system_message(f"```\n{scan_project()}\n```")
        elif action == "/image":
            if len(parts) < 2:
                chat.add_error("用法: /image <路径>")
            else:
                path = Path(parts[1])
                if path.exists():
                    self._pending_image = str(path)
                    chat.add_system_message(f"📸 已加载: {path}")
                else:
                    chat.add_error(f"不存在: {path}")
        elif action == "/save":
            self._save_session()
            chat.add_system_message("✅ 已保存")
        elif action == "/load":
            await self._load_session(chat)
        elif action == "/cache":
            from ..adapter.cache import get_tool_cache, get_response_cache
            tc = get_tool_cache()
            rc = get_response_cache()
            chat.add_system_message(
                f"📊 缓存: 工具{tc.hit_rate:.0%} ({tc.hits}中/{tc.misses}未) | "
                f"响应{rc.hit_rate:.0%} ({rc.hits}中/{rc.misses}未)"
            )
        else:
            chat.add_error(f"未知命令: {action}")

    def _show_setup(self) -> None:
        self.run_worker(self._do_show_setup())

    async def _do_show_setup(self) -> None:
        configured = await self.push_screen_wait(SetupScreen())
        if configured:
            from ..config import reload_config
            reload_config()
            from ..adapter.client import MiMoClient
            from ..agent.loop import AgentLoop
            from ..agent.state import SessionState
            self._agent_loop = AgentLoop(MiMoClient(), SessionState())
            self.query_one(ChatPanel).add_system_message("✅ 已更新")

    def _save_session(self) -> None:
        if self._agent_loop and self._agent_loop.state.messages:
            from ..storage.session import get_store
            store = get_store()
            sid = store.get_kv("current_session") or store.create_session().id
            store.set_kv("current_session", sid)
            store.save_messages(sid, self._agent_loop.state.messages)

    async def _load_session(self, chat: ChatPanel) -> None:
        from ..storage.session import get_store
        store = get_store()
        sid = store.get_kv("current_session")
        if sid:
            session = store.get_session(sid)
            if session and session.messages:
                chat.clear()
                for msg in session.messages:
                    if msg.role == "user":
                        chat.add_user_message(msg.content)
                    elif msg.role == "assistant":
                        chat.add_assistant_message(msg.content)
                chat.add_system_message(f"📂 已恢复 {len(session.messages)} 条消息")
                return
        chat.add_system_message("没有找到保存的会话")

    # ── 键盘 ────────────────────────────────────────────

    def action_clear(self) -> None:
        self.query_one(ChatPanel).clear()
        self.query_one(ChatPanel).on_mount()
        self.query_one(TodoPanel).set_todos([])

    def action_save_session(self) -> None:
        self._save_session()
        self.query_one(ChatPanel).add_system_message("✅ 已保存")

    def action_focus_input(self) -> None:
        self.set_focus(self.query_one("#user-input", Input))

    # ── 辅助 ────────────────────────────────────────────

    def _extract_image_paths(self, text: str) -> list[str]:
        paths = []
        for word in text.split():
            if any(word.lower().endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")):
                path = Path(word.strip("\"'"))
                if path.exists():
                    paths.append(str(path))
        return paths

    def _clean_input(self, text: str, image_paths: list[str]) -> str:
        clean = text
        for p in image_paths:
            clean = clean.replace(p, "").replace(f"'{p}'", "").replace(f'"{p}"', "")
        return clean.strip()
