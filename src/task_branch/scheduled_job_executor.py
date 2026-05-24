"""定时任务动作执行"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict

from .branch_chat_service import BranchChatSettings, run_branch_chat
from .incremental_evaluator import IncrementalEvaluator
from .knowledge_service import KnowledgeService
from .models import BranchStatus
from .scheduled_jobs import ScheduledJob
from .storage import TaskStorage
from .tool_registry import ToolContext, ToolRegistry


class ScheduledJobExecutor:
    def __init__(
        self,
        *,
        task_storage: TaskStorage,
        knowledge_service: KnowledgeService,
        tool_registry: ToolRegistry,
        evaluator: IncrementalEvaluator,
        chat_settings: Callable[[], BranchChatSettings],
        get_external_search: Callable[[], Any],
        record_chat_insight: Callable[..., Any],
        record_evaluation_insights: Callable[..., Any],
        project_root: Path,
    ):
        self.task_storage = task_storage
        self.knowledge_service = knowledge_service
        self.tool_registry = tool_registry
        self.evaluator = evaluator
        self.chat_settings = chat_settings
        self.get_external_search = get_external_search
        self.record_chat_insight = record_chat_insight
        self.record_evaluation_insights = record_evaluation_insights
        self.project_root = project_root

    async def __call__(self, job: ScheduledJob) -> Dict[str, Any]:
        if job.action == "branch_chat":
            return await self._branch_chat(job)
        if job.action == "evaluate_branch":
            return await self._evaluate_branch(job)
        if job.action == "run_tool":
            return await self._run_tool(job)
        raise ValueError(f"未知动作: {job.action}")

    async def _branch_chat(self, job: ScheduledJob) -> Dict[str, Any]:
        payload = job.payload
        branch_id = payload.get("branch_id")
        message = (payload.get("message") or "").strip()
        if not branch_id or not message:
            raise ValueError("branch_chat 需要 branch_id 与 message")

        branch = self.task_storage.get_branch(branch_id)
        if not branch:
            raise ValueError(f"分支不存在: {branch_id}")

        prefix = payload.get("prefix") or "[定时任务] "
        user_ts = __import__("time").time()
        user_content = f"{prefix}{message}".strip()
        self.task_storage.add_chat_message(
            branch_id=branch_id,
            role="user",
            content=user_content,
            timestamp=user_ts,
        )
        chat = await run_branch_chat(
            branch=branch,
            message=message,
            task_storage=self.task_storage,
            knowledge_service=self.knowledge_service,
            tool_registry=self.tool_registry,
            settings=self.chat_settings(),
            get_external_search=self.get_external_search,
            model=payload.get("model"),
            user_prefix=prefix,
            user_already_persisted=True,
            project_root=self.project_root,
        )
        self.task_storage.add_chat_message(
            branch_id=branch_id,
            role="assistant",
            content=chat["assistant_content"],
            timestamp=chat["timestamp"],
        )

        try:
            await self.record_chat_insight(
                branch=branch,
                task_id=branch.task_id,
                user_message=user_content,
                assistant_message=chat["assistant_content"],
            )
        except Exception:
            pass

        preview = chat["assistant_content"][:200]
        return {
            "action": "branch_chat",
            "branch_id": branch_id,
            "summary": f"已发送对话: {preview}",
            "tools_used": chat.get("tools_used") or [],
        }

    async def _evaluate_branch(self, job: ScheduledJob) -> Dict[str, Any]:
        payload = job.payload
        branch_id = payload.get("branch_id")
        task_id = payload.get("task_id")
        if not branch_id:
            raise ValueError("evaluate_branch 需要 branch_id")

        branch = self.task_storage.get_branch(branch_id)
        if not branch:
            raise ValueError(f"分支不存在: {branch_id}")

        task_id = task_id or branch.task_id
        chat_history = self.task_storage.get_effective_chat_history(branch_id)
        milestone = {
            "name": "定时评估",
            "description": f"定时任务 {job.name} · {len(chat_history)} 条对话",
            "artifact": {"type": "chat", "messages": chat_history[-20:]},
        }
        result = await self.evaluator.evaluate_milestone(branch, milestone)

        self.task_storage.update_branch_evaluation(branch_id, result.score)
        if result.should_stop:
            self.task_storage.update_branch_status(branch_id, BranchStatus.PRUNED)
        else:
            self.task_storage.update_branch_status(branch_id, BranchStatus.COMPLETED)

        try:
            await self.record_evaluation_insights(
                branch=branch,
                task_id=task_id,
                score=result.score,
                reasoning=result.reasoning or "",
                should_stop=result.should_stop,
            )
        except Exception:
            pass

        return {
            "action": "evaluate_branch",
            "branch_id": branch_id,
            "score": result.score,
            "summary": f"评估完成: {result.score:.1f}/10",
        }

    async def _run_tool(self, job: ScheduledJob) -> Dict[str, Any]:
        payload = job.payload
        tool_name = payload.get("tool_name")
        arguments = payload.get("arguments") or {}
        branch_id = payload.get("branch_id")

        if not tool_name:
            raise ValueError("run_tool 需要 tool_name")

        branch = None
        if branch_id:
            branch = self.task_storage.get_branch(branch_id)
            if not branch:
                raise ValueError(f"分支不存在: {branch_id}")

        if branch is None:
            tasks = self.task_storage.get_all_tasks()
            if not tasks:
                raise ValueError("run_tool 需要 branch_id 或至少存在一个任务")
            task = tasks[0]
            branches = self.task_storage.get_branches_by_task(task.id)
            if not branches:
                raise ValueError("无可用分支作为工具上下文")
            branch = branches[0]

        ctx = ToolContext(
            branch=branch,
            task_storage=self.task_storage,
            extras={
                "external_search": self.get_external_search(),
                "branch_workspace": str(self.project_root),
            },
        )
        raw = await self.tool_registry.execute(tool_name, arguments, ctx)
        try:
            data = json.loads(raw)
            summary = data.get("summary") or raw[:300]
        except json.JSONDecodeError:
            summary = raw[:300]

        return {
            "action": "run_tool",
            "tool_name": tool_name,
            "summary": summary,
        }
