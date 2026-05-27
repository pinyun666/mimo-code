"""Todo 进度面板."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import Static


class TodoPanel(VerticalScroll):
    """Todo 任务进度面板."""

    DEFAULT_CSS = """
    TodoPanel {
        width: 24;
        background: $surface;
        border-left: solid $primary-background;
        padding: 0 1;
    }
    TodoPanel .todo-title {
        text-style: bold;
        color: $accent;
        padding: 1 0;
    }
    TodoPanel .todo-item {
        padding: 0 1;
    }
    TodoPanel .todo-done {
        color: $success;
        text-style: strike;
    }
    TodoPanel .todo-active {
        color: $warning;
        text-style: bold;
    }
    TodoPanel .todo-pending {
        color: $text-muted;
    }
    """

    def __init__(self):
        super().__init__()
        self._items: list[tuple[str, str]] = []  # (status, content)

    def on_mount(self) -> None:
        self._refresh()

    def set_todos(self, items: list[dict]) -> None:
        """设置 Todo 列表.

        items = [{"content": "...", "status": "pending|in_progress|completed"}, ...]
        """
        self._items = [(i.get("status", "pending"), i.get("content", "")) for i in items]
        self._refresh()

    def update_item(self, index: int, status: str) -> None:
        if 0 <= index < len(self._items):
            self._items[index] = (status, self._items[index][1])
            self._refresh()

    def _refresh(self) -> None:
        for child in list(self.children):
            if isinstance(child, Static):
                child.remove()

        self.mount(Static("📋 任务", classes="todo-title"))

        if not self._items:
            self.mount(Static("（暂无任务）", classes="todo-pending"))
            return

        icons = {"completed": "✅", "in_progress": "🔄", "pending": "⬜"}
        classes = {"completed": "todo-done", "in_progress": "todo-active", "pending": "todo-pending"}

        for status, content in self._items:
            icon = icons.get(status, "⬜")
            cls = classes.get(status, "todo-pending")
            self.mount(Static(f"{icon} {content}", classes=cls))
