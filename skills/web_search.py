"""Web 搜索 Skill"""

from __future__ import annotations

import json
from typing import Any, Dict

from task_branch.tool_registry import ToolContext, ToolRegistry
from task_branch.web_search_service import search_web


def register(registry: ToolRegistry) -> None:
    async def web_search(args: Dict[str, Any], _ctx: ToolContext) -> str:
        data = await search_web(
            query=args.get("query") or "",
            max_results=int(args.get("max_results") or 5),
        )
        return json.dumps(data, ensure_ascii=False)

    registry.register(
        "web_search",
        "在互联网上搜索最新信息、教程、文档或新闻（DuckDuckGo）。用户问实时信息、外部资料时使用。",
        {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "搜索关键词或完整问题",
                },
                "max_results": {
                    "type": "integer",
                    "description": "返回条数，默认 5，最多 10",
                },
            },
            "required": ["query"],
        },
        web_search,
        source="skill:web_search",
    )
