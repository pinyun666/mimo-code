"""项目文件树面板."""

from __future__ import annotations

from pathlib import Path

from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import Static, Tree
from textual.widgets.tree import TreeNode

from ..config import settings

IGNORE_DIRS = {".git", "__pycache__", ".venv", "node_modules", ".mypy_cache",
               ".pytest_cache", "dist", "build", ".next", ".nuxt", "target",
               "coverage", ".cache", ".mimo", ".reasonix", ".claude"}


class FileTree(VerticalScroll):
    """项目文件树."""

    DEFAULT_CSS = """
    FileTree {
        width: 30;
        background: $surface;
        border-right: solid $primary-background;
        padding: 0 1;
    }
    FileTree Tree {
        height: 1fr;
    }
    FileTree .tree-label {
        color: $text;
    }
    FileTree .tree-dir {
        color: $accent;
        text-style: bold;
    }
    FileTree .tree-file {
        color: $text-muted;
    }
    FileTree .tree-py {
        color: #569cd6;
    }
    """

    def __init__(self, root: Path | None = None):
        super().__init__()
        self.root = root or settings.workspace

    def on_mount(self) -> None:
        self._build_tree()

    def _build_tree(self) -> None:
        tree = Tree(self.root.name)
        tree.show_root = True
        self._add_dir(tree.root, self.root)
        self.mount(tree)

    def _add_dir(self, parent: TreeNode, path: Path, depth: int = 0) -> None:
        if depth > 3:
            return
        try:
            entries = sorted(path.iterdir(), key=lambda e: (not e.is_dir(), e.name.lower()))
        except PermissionError:
            return

        dirs = [e for e in entries if e.is_dir() and e.name not in IGNORE_DIRS]
        files = [e for e in entries if e.is_file()]

        for entry in dirs[:15]:
            self._add_dir(parent.add(entry.name), entry, depth + 1)
        for entry in files[:15]:
            parent.add_leaf(entry.name)

    def refresh_tree(self, root: Path | None = None) -> None:
        if root:
            self.root = root
        for child in self.children:
            if isinstance(child, Tree):
                child.remove()
        self._build_tree()
