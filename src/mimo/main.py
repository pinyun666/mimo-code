"""MiMo Code 主入口 — 多模态终端编程 Agent."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.live import Live
from rich.spinner import Spinner
from rich.text import Text

from .config import settings, reload_config
from .adapter.client import MiMoClient, text_message, vision_message
from .agent.loop import AgentLoop
from .agent.state import SessionState
from .tools.registry import registry
from .tools.file_ops import ReadFileTool, WriteFileTool, EditFileTool, ListDirectoryTool
from .tools.shell import ShellTool
from .tools.search import GrepTool, FindFilesTool
from .tools.screenshot import ScreenshotTool
from .tools.diagram import DiagramTool
from .tools.visual_diff import VisualDiffTool

# ── 日志 ────────────────────────────────────────────────

logging.basicConfig(
    level=logging.WARNING,
    format="%(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("mimo")

# ── Rich Console ─────────────────────────────────────────

console = Console()
error_console = Console(stderr=True)


# ── 工具注册 ─────────────────────────────────────────────

def _register_default_tools() -> None:
    """注册所有默认工具."""
    registry.register(ReadFileTool())
    registry.register(WriteFileTool())
    registry.register(EditFileTool())
    registry.register(ListDirectoryTool())
    registry.register(ShellTool())
    registry.register(GrepTool())
    registry.register(FindFilesTool())
    registry.register(ScreenshotTool())
    registry.register(DiagramTool())
    registry.register(VisualDiffTool())


# ── 命令处理 ─────────────────────────────────────────────

async def cmd_query(args: argparse.Namespace) -> None:
    """单次查询模式 (--query / -q)."""
    client = MiMoClient()
    try:
        if args.image:
            # 多模态模式
            msg = vision_message("user", args.query, [args.image])
            console.print("[dim]🖼️  图片模式[/]")
        else:
            msg = text_message("user", args.query)

        console.print("[dim]🤖 MiMo 回复:[/]\n")
        full = ""
        async for delta in client.chat([msg]):
            full += delta
            console.print(delta, end="")
        console.print()
    finally:
        await client.close()


async def cmd_tui(args: argparse.Namespace) -> None:
    """Textual TUI 模式."""
    _register_default_tools()

    from .ui.app import MimoApp

    client = MiMoClient()
    state = SessionState()
    agent_loop = AgentLoop(client, state)

    app = MimoApp(
        agent_loop=agent_loop,
        image_paths=args.image_paths if hasattr(args, 'image_paths') else [],
    )

    try:
        await app.run_async()
    finally:
        await client.close()


async def cmd_repl(args: argparse.Namespace) -> None:
    """交互式 REPL 模式（默认）."""
    _register_default_tools()

    client = MiMoClient()
    state = SessionState()
    loop = AgentLoop(client, state)

    console.print(Panel.fit(
        "[bold cyan]MiMo Code[/] — 多模态终端编程 Agent\n"
        f"模型: {settings.chat_model} | 视觉: {settings.vision_model}\n"
        "输入 [bold]/help[/] 查看命令 | [bold]/exit[/] 退出\n"
        "支持拖入图片路径进行多模态对话",
        title="🚀 启动",
    ))

    try:
        while True:
            # 读取输入
            try:
                user_input = console.input("\n[bold green]▸[/] ").strip()
            except (KeyboardInterrupt, EOFError):
                console.print("\n👋 再见！")
                break

            if not user_input:
                continue

            # 处理命令
            if user_input.startswith("/"):
                await _handle_command(user_input, client, state, args)
                continue

            # --- Agent 模式：发送给 Agent 循环 ---
            image_paths = _extract_image_paths(user_input)
            clean_input = _clean_input(user_input, image_paths)

            console.print()

            try:
                async for chunk in loop.run(clean_input, image_paths or None):
                    if chunk.startswith("🔍") or chunk.startswith("🔧") or chunk.startswith("✅") or chunk.startswith("❌") or chunk.startswith("⚠️"):
                        console.print(chunk, end="")
                    else:
                        # 直接打印流式文本，不加换行
                        console.print(chunk, end="")
            except Exception as e:
                console.print()
                error_console.print(f"[red]错误: {e}[/]")
                logger.exception("Agent loop error")

    finally:
        await client.close()


# ── REPL 命令 ────────────────────────────────────────────

async def _handle_command(
    cmd: str,
    client: MiMoClient,
    state: SessionState,
    args: argparse.Namespace,
) -> None:
    """处理 REPL 元命令."""
    parts = cmd.split()
    action = parts[0].lower()

    if action == "/exit" or action == "/quit":
        console.print("👋 再见！")
        sys.exit(0)

    elif action == "/help":
        console.print(Markdown("""
**MiMo Code 命令**

| 命令 | 说明 |
|---|---|
| `/help` | 显示此帮助 |
| `/tools` | 列出可用工具 |
| `/project` | 显示项目结构 |
| `/clear` | 清除对话历史 |
| `/image <路径>` | 加载图片进行多模态对话 |
| `/exit` | 退出 |
"""))

    elif action == "/tools":
        tools_str = registry.describe_all()
        console.print(Panel(tools_str, title="🔧 可用工具"))

    elif action == "/project":
        from .context.project import scan_project
        tree = scan_project()
        console.print(Panel(tree, title="📁 项目结构"))

    elif action == "/clear":
        state.messages.clear()
        console.print("[dim]对话历史已清除[/]")

    elif action == "/image":
        if len(parts) < 2:
            error_console.print("[red]用法: /image <图片路径>[/]")
        else:
            path = Path(parts[1])
            if path.exists():
                console.print(f"[dim]📸 已加载图片: {path}[/]")
            else:
                error_console.print(f"[red]图片不存在: {path}[/]")

    else:
        error_console.print(f"[red]未知命令: {action}，输入 /help 查看帮助[/]")


# ── 辅助 ────────────────────────────────────────────────

def _extract_image_paths(user_input: str) -> list[str]:
    """从用户输入中提取存在的图片路径."""
    paths = []
    for word in user_input.split():
        # 检测常见图片扩展名
        if any(word.lower().endswith(ext) for ext in
               (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg")):
            path = Path(word.strip("\"'"))
            if path.exists():
                paths.append(str(path))
    return paths


def _clean_input(user_input: str, image_paths: list[str]) -> str:
    """移除输入中的图片路径，返回纯文本."""
    clean = user_input
    for p in image_paths:
        clean = clean.replace(p, "").replace(f"'{p}'", "").replace(f'"{p}"', "")
    return clean.strip()


# ── CLI 入口 ─────────────────────────────────────────────

def main() -> None:
    """CLI 入口."""
    parser = argparse.ArgumentParser(
        prog="mimo",
        description="MiMo Code — 多模态终端编程 Agent",
    )
    parser.add_argument(
        "-q", "--query",
        help="单次查询模式（非交互）",
    )
    parser.add_argument(
        "-i", "--image",
        help="图片路径（配合 -q 使用，启用视觉模式）",
    )
    parser.add_argument(
        "--env-file",
        help="指定 .env 文件路径",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="详细日志",
    )
    parser.add_argument(
        "--tui",
        action="store_true",
        default=True,
        help="使用 Textual TUI 界面（默认）",
    )
    parser.add_argument(
        "--no-tui",
        action="store_true",
        help="使用简洁 REPL 模式",
    )
    parser.add_argument(
        "image_paths",
        nargs="*",
        help="启动时加载的图片路径",
    )

    args = parser.parse_args()

    # 配置
    if args.env_file:
        reload_config(args.env_file)
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # 路由
    if args.query:
        asyncio.run(cmd_query(args))
    elif args.no_tui:
        asyncio.run(cmd_repl(args))
    else:
        asyncio.run(cmd_tui(args))


if __name__ == "__main__":
    main()
