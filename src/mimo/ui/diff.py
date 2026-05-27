"""Diff 展示组件 — 代码修改对比视图."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Static, Button, Header


class DiffView(VerticalScroll):
    """代码差异展示组件.

    用法:
        diff_view = DiffView()
        diff_view.show_diff(original_text, modified_text, "src/main.py")
    """

    DEFAULT_CSS = """
    DiffView {
        background: $surface;
        padding: 1;
        overflow-y: auto;
    }
    DiffView .diff-header {
        text-style: bold;
        color: $text;
        padding: 0 1;
    }
    DiffView .diff-add {
        color: #4ec9b0;
        background: #1a3a2a;
    }
    DiffView .diff-remove {
        color: #f44747;
        background: #3a1a1a;
    }
    DiffView .diff-context {
        color: $text-muted;
    }
    DiffView .diff-hunk {
        color: #569cd6;
    }
    """

    def __init__(self, title: str = "Diff"):
        super().__init__()
        self.title = title

    def show_diff(self, original: str, modified: str, filename: str = "") -> None:
        """显示差异."""
        import difflib

        self.remove_children()

        # 标题
        header = Static(f"[bold]📝 {filename or self.title}[/]", classes="diff-header")
        self.mount(header)

        diff_lines = list(difflib.unified_diff(
            original.splitlines(keepends=True),
            modified.splitlines(keepends=True),
            fromfile="a/" + (filename or "original"),
            tofile="b/" + (filename or "modified"),
            lineterm="",
        ))

        if not diff_lines:
            self.mount(Static("(无变化)", classes="diff-context"))
            return

        for line in diff_lines[:200]:  # 截断过长的 diff
            if line.startswith("+"):
                self.mount(Static(line.rstrip(), classes="diff-add"))
            elif line.startswith("-"):
                self.mount(Static(line.rstrip(), classes="diff-remove"))
            elif line.startswith("@@"):
                self.mount(Static(line.rstrip(), classes="diff-hunk"))
            else:
                self.mount(Static(line.rstrip(), classes="diff-context"))


class DiffModal(ModalScreen):
    """Diff 弹窗 — 全屏显示代码差异."""

    DEFAULT_CSS = """
    DiffModal {
        align: center middle;
    }
    DiffModal > VerticalScroll {
        width: 90%;
        height: 90%;
        background: $surface;
        border: solid $accent;
        padding: 1;
    }
    """

    def __init__(self, original: str, modified: str, filename: str = ""):
        super().__init__()
        self.original = original
        self.modified = modified
        self.filename = filename

    def compose(self) -> ComposeResult:
        with VerticalScroll():
            yield Static(f"[bold]Diff: {self.filename}[/]", id="diff-title")
            yield DiffView(self.filename)

    def on_mount(self) -> None:
        diff_view = self.query_one(DiffView)
        diff_view.show_diff(self.original, self.modified, self.filename)

    def key_escape(self) -> None:
        self.dismiss()
