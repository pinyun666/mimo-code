"""API Key 配置引导页面 — 首次启动时自动弹出."""

from __future__ import annotations

from pathlib import Path

from textual.app import ComposeResult
from textual.containers import Container, Vertical, Horizontal
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    Input,
    Label,
    Static,
)


class SetupScreen(ModalScreen[bool]):
    """首次启动配置页.

    用户填写 MiMo API Key 等信息，保存到 .env 文件。
    返回 True 表示配置完成，False 表示跳过。
    """

    DEFAULT_CSS = """
    SetupScreen {
        align: center middle;
    }

    SetupScreen > Container {
        width: 56;
        max-height: 90%;
        background: $surface;
        border: thick $accent;
        padding: 2 3;
    }

    SetupScreen .title {
        text-align: center;
        text-style: bold;
        color: $accent;
        padding: 1 0;
    }

    SetupScreen .subtitle {
        text-align: center;
        color: $text-muted;
        padding: 0 0 1 0;
    }

    SetupScreen .field-label {
        padding: 1 0 0 0;
        color: $text;
    }

    SetupScreen Input {
        margin: 0 0 1 0;
        width: 100%;
    }

    SetupScreen Input.-valid {
        border: solid $success;
    }

    SetupScreen Input.-invalid {
        border: solid $error;
    }

    SetupScreen #api-key-input {
        /* API Key 字段样式 */
    }

    SetupScreen #hint-text,
    SetupScreen .hint {
        color: $text-muted;
        text-style: italic;
        padding: 0 0 1 0;
    }

    SetupScreen #error-text {
        color: $error;
        padding: 1 0;
    }

    SetupScreen #buttons {
        padding: 1 0 0 0;
        align-horizontal: center;
    }

    SetupScreen Button {
        margin: 0 1;
        min-width: 16;
    }
    """

    def __init__(self):
        super().__init__()
        self._env_path = self._find_env_path()

    def compose(self) -> ComposeResult:
        with Container():
            yield Static("🚀 MiMo Code", classes="title")
            yield Static("多模态终端编程 Agent · 专为小米 MiMo 模型优化", classes="subtitle")
            yield Static(
                "首次使用需要配置 MiMo API 密钥。\n"
                "如果你还没有 API Key，可以先用默认配置进入，之后用 /setup 重新配置。",
                id="hint-text",
            )

            yield Label("API Key *", classes="field-label")
            yield Input(
                placeholder="sk-... 或你的 MiMo API Key",
                id="api-key-input",
                password=True,
            )
            yield Static("填写 API Key 后按 Enter 保存，Tab 切换字段", classes="hint")

            yield Label("API 地址", classes="field-label")
            yield Input(
                placeholder="https://api.xiaomi.com/v1",
                id="base-url-input",
                value="https://api.xiaomi.com/v1",
            )

            yield Label("对话模型", classes="field-label")
            yield Input(
                placeholder="mimo-chat",
                id="chat-model-input",
                value="mimo-chat",
            )

            yield Label("视觉模型", classes="field-label")
            yield Input(
                placeholder="mimo-vision",
                id="vision-model-input",
                value="mimo-vision",
            )

            yield Static("", id="error-text")

            with Horizontal(id="buttons"):
                yield Button("跳过 (Skip)", variant="default", id="skip-btn")
                yield Button("✅ 保存并开始", variant="primary", id="save-btn")

    def on_mount(self) -> None:
        """自动聚焦 API Key 输入框."""
        self.query_one("#api-key-input", Input).focus()

    # ── 按钮事件 ────────────────────────────────────────

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "save-btn":
            if await self._save_config():
                self.dismiss(True)
        elif event.button.id == "skip-btn":
            self.dismiss(False)

    # ── 键盘事件 ────────────────────────────────────────

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        """任意输入框按 Enter → 尝试保存."""
        if await self._save_config():
            self.dismiss(True)

    # ── 保存逻辑 ────────────────────────────────────────

    async def _save_config(self) -> bool:
        """保存配置到 .env 文件."""
        api_key = self.query_one("#api-key-input", Input).value.strip()
        base_url = self.query_one("#base-url-input", Input).value.strip()
        chat_model = self.query_one("#chat-model-input", Input).value.strip()
        vision_model = self.query_one("#vision-model-input", Input).value.strip()

        # 验证
        if not api_key:
            self._show_error("⚠️ 请填写 API Key（或点击「跳过」稍后配置）")
            self.query_one("#api-key-input", Input).focus()
            return False

        # 写入 .env
        try:
            self._write_env(api_key, base_url, chat_model, vision_model)
            self._show_error("")  # 清除错误
            return True
        except Exception as e:
            self._show_error(f"❌ 保存失败: {e}")
            return False

    def _write_env(
        self,
        api_key: str,
        base_url: str,
        chat_model: str,
        vision_model: str,
    ) -> None:
        """写入 .env 文件."""
        content = f"""# MiMo API 配置
MIMO_API_KEY={api_key}
MIMO_BASE_URL={base_url}
MIMO_CHAT_MODEL={chat_model}
MIMO_VISION_MODEL={vision_model}

# 图片处理配置
MIMO_IMAGE_MAX_SIZE=1568
MIMO_IMAGE_QUALITY=85
MIMO_MAX_IMAGES_PER_TURN=5

# Agent 配置
MIMO_MAX_TOOL_CALLS=20
MIMO_CONTEXT_WINDOW=32000
"""
        self._env_path.write_text(content, encoding="utf-8")

    def _show_error(self, msg: str) -> None:
        self.query_one("#error-text", Static).update(msg)

    @staticmethod
    def _find_env_path() -> Path:
        """查找或创建 .env 文件路径."""
        # 默认：当前工作目录下的 .env
        env_path = Path(".env")
        return env_path


def is_configured() -> bool:
    """检查是否已完成 API Key 配置."""
    from ..config import settings
    return bool(settings.api_key and settings.api_key != "your-api-key-here")
