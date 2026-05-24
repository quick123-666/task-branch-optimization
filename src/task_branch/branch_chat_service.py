"""分支对话执行（Web API 与定时任务共用）"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import litellm

from .agent_runner import run_agent_chat
from .knowledge_service import KnowledgeService
from .models import TaskBranch
from .storage import TaskStorage
from .tool_registry import ToolContext, ToolRegistry


@dataclass
class BranchChatSettings:
    agent_tools_enabled: bool = True
    agent_passive_rag_enabled: bool = False
    default_model: str = ""


async def run_branch_chat(
    *,
    branch: TaskBranch,
    message: str,
    task_storage: TaskStorage,
    knowledge_service: KnowledgeService,
    tool_registry: ToolRegistry,
    settings: BranchChatSettings,
    get_external_search: Callable[[], Any],
    model: Optional[str] = None,
    user_prefix: str = "",
    user_already_persisted: bool = False,
    project_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """向分支发送用户消息并生成助手回复（不写库，由调用方持久化）"""
    user_text = f"{user_prefix}{message}".strip()
    model = model or settings.default_model

    chat_history = task_storage.get_effective_chat_history(branch.id)

    knowledge: Dict[str, Any] = {}
    sibling_insights: List[str] = []
    knowledge_block = ""

    if settings.agent_passive_rag_enabled:
        knowledge = await knowledge_service.search_for_prompt(
            query=user_text,
            task_id=branch.task_id,
            limit=5,
        )
        sibling_insights = knowledge_service.get_sibling_insights(task_storage, branch)
        knowledge_block = knowledge_service.format_knowledge_block(knowledge, sibling_insights)

    tools_hint = ""
    if settings.agent_tools_enabled and tool_registry.list_tools():
        names = ", ".join(t["name"] for t in tool_registry.list_tools())
        tools_hint = f"\n- 可调用工具: {names}。需要实时数据时优先调用工具，勿编造。"

    system_prompt = f"""你是 Task Branch 分支对话助手，直接回答用户问题、给出可执行建议。

当前分支上下文（仅供参考，不要当作对话限制）：
- 任务描述: {branch.task_description}
- 分支 ID: {branch.id[:12]}
- 深度: {branch.depth}
- 状态: {branch.status.value}

规则：
- 用户问什么就答什么，不要判断「是否偏离分支」。
- 禁止要求用户回复「继续」、禁止提及 end_branch 等不存在的命令。
- 不要阻止用户换话题；切换分支/任务由用户在界面操作，不是你来说教。
- 若涉及代码，使用 markdown 代码块。{tools_hint}"""

    if knowledge_block:
        system_prompt += f"\n\n---\n\n{knowledge_block}"

    messages = [{"role": "system", "content": system_prompt}]
    for msg in chat_history:
        messages.append({"role": msg["role"], "content": msg["content"]})
    if not user_already_persisted:
        messages.append({"role": "user", "content": user_text})

    tool_ctx = ToolContext(
        branch=branch,
        task_storage=task_storage,
        extras={
            "external_search": get_external_search(),
            "branch_workspace": str(project_root) if project_root else None,
        },
    )

    agent_result = None
    assistant_content = ""

    try:
        if settings.agent_tools_enabled and tool_registry.list_tools():
            agent_result = await run_agent_chat(
                model=model,
                messages=messages,
                registry=tool_registry,
                context=tool_ctx,
            )
            assistant_content = agent_result.content + agent_result.format_tools_footer()
        else:
            response = await litellm.acompletion(
                model=model,
                messages=messages,
                max_tokens=2048,
                temperature=0.7,
            )
            assistant_content = response.choices[0].message.content or ""
    except Exception as exc:
        err_text = str(exc).lower()
        if settings.agent_tools_enabled and ("tool" in err_text or "function" in err_text):
            try:
                response = await litellm.acompletion(
                    model=model,
                    messages=messages,
                    max_tokens=2048,
                    temperature=0.7,
                )
                assistant_content = response.choices[0].message.content or ""
            except Exception as exc2:
                assistant_content = f"LLM 调用失败: {exc2}"
        else:
            assistant_content = f"LLM 调用失败: {exc}"

    tools_used = [tc.to_dict() for tc in (agent_result.tool_calls if agent_result else [])]

    return {
        "user_message": user_text,
        "assistant_content": assistant_content,
        "tools_used": tools_used,
        "timestamp": time.time(),
        "knowledge_used": {
            "patterns": len(knowledge.get("patterns") or []),
            "anti_patterns": len(knowledge.get("anti_patterns") or []),
            "external": len(knowledge.get("external") or []),
            "siblings": len(sibling_insights),
        },
    }
