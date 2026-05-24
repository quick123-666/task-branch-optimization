"""内置运行时工具"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from .execution_sandbox import (
    exec_tools_enabled,
    list_directory,
    read_file_content,
    run_shell,
    write_file_content,
)
from .knowledge_service import KnowledgeService
from .tool_registry import ToolContext, ToolRegistry
from .weather_service import get_default_city, weather_service


def register_builtin_tools(
    registry: ToolRegistry,
    knowledge_service: KnowledgeService,
    project_root: Path,
    skill_service: Any = None,
) -> None:
    """注册 weather / knowledge / branch / execution 等内置工具"""
    root = project_root.resolve()

    async def get_weather(args: Dict[str, Any], _ctx: ToolContext) -> str:
        city = (args.get("city") or "").strip() or get_default_city()
        data = await weather_service.get_weather(city)
        return json.dumps(data, ensure_ascii=False)

    async def search_knowledge(args: Dict[str, Any], ctx: ToolContext) -> str:
        query = (args.get("query") or "").strip()
        if not query:
            return json.dumps({"ok": False, "error": "query 不能为空"}, ensure_ascii=False)

        limit = min(int(args.get("limit") or 8), 20)
        mode = args.get("mode") or "keyword"

        bundle = await knowledge_service.search_for_prompt(
            query=query,
            task_id=ctx.branch.task_id,
            limit=limit,
        )
        siblings = knowledge_service.get_sibling_insights(ctx.task_storage, ctx.branch)
        block = knowledge_service.format_knowledge_block(bundle, siblings)

        external = ctx.extras.get("external_search")
        external_hits = []
        if external and mode in ("keyword", "hybrid"):
            try:
                external_hits = external.keyword_search(query, limit=limit)
            except Exception:
                external_hits = []

        return json.dumps(
            {
                "ok": True,
                "query": query,
                "summary": block or "未找到相关知识",
                "patterns": bundle.get("patterns") or [],
                "anti_patterns": bundle.get("anti_patterns") or [],
                "external": [r.get("content", "") for r in external_hits if r.get("content")],
                "sibling_insights": siblings,
            },
            ensure_ascii=False,
        )

    async def get_branch_info(_args: Dict[str, Any], ctx: ToolContext) -> str:
        branch = ctx.branch
        siblings = knowledge_service.get_sibling_insights(ctx.task_storage, branch)
        return json.dumps(
            {
                "task_id": branch.task_id,
                "branch_id": branch.id,
                "task_description": branch.task_description,
                "depth": branch.depth,
                "status": branch.status.value,
                "score": branch.evaluation.score if branch.evaluation else None,
                "sibling_insights": siblings,
            },
            ensure_ascii=False,
        )

    registry.register(
        "get_weather",
        "查询指定城市的实时天气与今日气温范围（Open-Meteo，无需 API Key）",
        {
            "type": "object",
            "properties": {
                "city": {
                    "type": "string",
                    "description": f"城市名，如 北京、上海；省略时使用默认城市（{get_default_city()}）",
                },
            },
        },
        get_weather,
        source="builtin",
    )

    registry.register(
        "search_knowledge",
        "搜索任务知识库与外部 askdb 知识，获取可复用模式、反模式与兄弟分支洞察",
        {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "搜索关键词或问题",
                },
                "limit": {
                    "type": "integer",
                    "description": "返回条数上限，默认 8",
                },
                "mode": {
                    "type": "string",
                    "enum": ["keyword", "hybrid"],
                    "description": "搜索模式，默认 keyword",
                },
            },
            "required": ["query"],
        },
        search_knowledge,
        source="builtin",
    )

    registry.register(
        "get_branch_info",
        "获取当前分支的任务描述、深度、评分及兄弟分支共享洞察",
        {"type": "object", "properties": {}},
        get_branch_info,
        source="builtin",
    )

    if not exec_tools_enabled():
        return

    async def run_shell_tool(args: Dict[str, Any], ctx: ToolContext) -> str:
        branch_cwd = ctx.extras.get("branch_workspace")
        data = await run_shell(
            args.get("command") or "",
            project_root=root,
            cwd=args.get("cwd") or branch_cwd,
            timeout=args.get("timeout_seconds"),
        )
        return json.dumps(data, ensure_ascii=False)

    async def read_file_tool(args: Dict[str, Any], ctx: ToolContext) -> str:
        branch_cwd = ctx.extras.get("branch_workspace")
        data = read_file_content(
            args.get("path") or "",
            project_root=root,
            cwd=args.get("cwd") or branch_cwd,
        )
        return json.dumps(data, ensure_ascii=False)

    async def write_file_tool(args: Dict[str, Any], ctx: ToolContext) -> str:
        branch_cwd = ctx.extras.get("branch_workspace")
        data = write_file_content(
            args.get("path") or "",
            args.get("content") or "",
            project_root=root,
            cwd=args.get("cwd") or branch_cwd,
            append=bool(args.get("append")),
        )
        return json.dumps(data, ensure_ascii=False)

    async def list_dir_tool(args: Dict[str, Any], ctx: ToolContext) -> str:
        branch_cwd = ctx.extras.get("branch_workspace")
        data = list_directory(
            args.get("path") or ".",
            project_root=root,
            cwd=args.get("cwd") or branch_cwd,
            limit=int(args.get("limit") or 100),
        )
        return json.dumps(data, ensure_ascii=False)

    registry.register(
        "run_shell",
        "在项目目录内执行 shell 命令（有超时与路径白名单，禁止危险命令）",
        {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "要执行的命令"},
                "cwd": {"type": "string", "description": "工作目录（相对项目根或绝对路径）"},
                "timeout_seconds": {"type": "integer", "description": "超时秒数，默认 60"},
            },
            "required": ["command"],
        },
        run_shell_tool,
        source="builtin:exec",
    )

    registry.register(
        "read_file",
        "读取项目白名单路径内的文本文件",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "文件路径"},
                "cwd": {"type": "string", "description": "解析相对路径的基准目录"},
            },
            "required": ["path"],
        },
        read_file_tool,
        source="builtin:exec",
    )

    registry.register(
        "write_file",
        "写入项目白名单路径内的文本文件（可追加）",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "文件路径"},
                "content": {"type": "string", "description": "写入内容"},
                "append": {"type": "boolean", "description": "是否追加"},
                "cwd": {"type": "string", "description": "解析相对路径的基准目录"},
            },
            "required": ["path", "content"],
        },
        write_file_tool,
        source="builtin:exec",
    )

    registry.register(
        "list_directory",
        "列出项目白名单路径内目录内容",
        {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "目录路径，默认 ."},
                "limit": {"type": "integer", "description": "最多条目数"},
                "cwd": {"type": "string", "description": "解析相对路径的基准目录"},
            },
        },
        list_dir_tool,
        source="builtin:exec",
    )

    if skill_service is not None:

        async def search_skills(args: Dict[str, Any], _ctx: ToolContext) -> str:
            query = (args.get("query") or "").strip().lower()
            packages = skill_service.list_packages()
            if query:
                packages = [
                    p
                    for p in packages
                    if query in p.name.lower() or query in p.description.lower()
                ]
            return json.dumps(
                {
                    "ok": True,
                    "count": len(packages),
                    "skills": [p.to_dict() for p in packages[:20]],
                },
                ensure_ascii=False,
            )

        registry.register(
            "search_skills",
            "搜索已安装的 Skill 包（含 _generated 自动沉淀）",
            {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "关键词，可空表示列出全部"},
                },
            },
            search_skills,
            source="builtin:skills",
        )
