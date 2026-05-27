"""Shell 执行工具."""

from __future__ import annotations

import asyncio
import shlex
from typing import Any

from .base import Tool, ToolResult


class ShellTool(Tool):
    name = "shell"
    description = "执行 Shell 命令（只读优先，危险操作需确认）"
    parameters = {
        "command": {"type": "str", "description": "要执行的命令", "required": True},
        "timeout": {"type": "int", "description": "超时秒数，默认 30", "required": False},
    }

    # 默认禁用的危险命令模式
    DANGEROUS_PATTERNS = [
        "rm ", "sudo ", "chmod ", "chown ", "mkfs", "dd ",
        "> /dev/", "shutdown", "reboot", "kill ", "pkill",
        "git push --force", "git push -f", "docker rm",
    ]

    async def execute(self, **kwargs: Any) -> ToolResult:
        cmd = kwargs["command"]
        timeout = kwargs.get("timeout", 30)

        # 危险命令检测
        for pattern in self.DANGEROUS_PATTERNS:
            if pattern in cmd:
                return ToolResult(
                    success=False,
                    output="",
                    error=f"命令包含危险操作 ({pattern})，已阻止。如需执行请手动操作。",
                )

        try:
            proc = await asyncio.create_subprocess_shell(
                cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=timeout
            )
        except asyncio.TimeoutError:
            return ToolResult(False, "", f"命令超时（>{timeout}s）: {cmd}")
        except Exception as e:
            return ToolResult(False, "", str(e))

        output = stdout.decode("utf-8", errors="replace")
        err_output = stderr.decode("utf-8", errors="replace")

        # 合并输出，截断过长内容
        full = output
        if err_output:
            full += f"\n[stderr]\n{err_output}"

        lines = full.splitlines()
        if len(lines) > 300:
            full = "\n".join(lines[:300]) + f"\n... (截断，共 {len(lines)} 行)"

        return ToolResult(
            success=proc.returncode == 0,
            output=full,
            error=None if proc.returncode == 0 else f"退出码: {proc.returncode}",
            metadata={"exit_code": proc.returncode},
        )
