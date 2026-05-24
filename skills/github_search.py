"""GitHub 找项目 Skill"""

from __future__ import annotations

import json
from typing import Any, Dict

from task_branch.tool_registry import ToolContext, ToolRegistry
from task_branch.github_search_service import search_github_repos


def register(registry: ToolRegistry) -> None:
    async def github_search(args: Dict[str, Any], _ctx: ToolContext) -> str:
        data = await search_github_repos(
            query=args.get("query") or "",
            language=args.get("language"),
            sort=args.get("sort") or "stars",
            limit=int(args.get("limit") or 10),
        )
        return json.dumps(data, ensure_ascii=False)

    registry.register(
        "search_github_projects",
        "在 GitHub 上搜索开源项目/仓库。用户要找框架、库、示例代码、star 高的项目时使用。",
        {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "搜索词，如 fastapi admin、react dashboard、llm agent",
                },
                "language": {
                    "type": "string",
                    "description": "限定编程语言，如 python、typescript、go",
                },
                "sort": {
                    "type": "string",
                    "enum": ["stars", "forks", "updated"],
                    "description": "排序方式，默认按 star 数",
                },
                "limit": {
                    "type": "integer",
                    "description": "返回仓库数量，默认 10，最多 30",
                },
            },
            "required": ["query"],
        },
        github_search,
        source="skill:github_search",
    )
