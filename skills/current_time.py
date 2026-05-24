"""示例 Skill 插件 — 复制此文件到 skills/ 目录并按需修改"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict

from task_branch.tool_registry import ToolContext, ToolRegistry


def register(registry: ToolRegistry) -> None:
    """项目启动时自动调用，向运行时注册自定义工具"""

    async def current_time(_args: Dict[str, Any], _ctx: ToolContext) -> str:
        now = datetime.now().astimezone()
        return json.dumps(
            {
                "ok": True,
                "iso": now.isoformat(),
                "formatted": now.strftime("%Y-%m-%d %H:%M:%S %Z"),
            },
            ensure_ascii=False,
        )

    registry.register(
        "current_time",
        "获取当前服务器本地日期与时间",
        {"type": "object", "properties": {}},
        current_time,
        source="skill:current_time",
    )
