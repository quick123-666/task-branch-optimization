"""
Task Branch Optimization - Web UI 后端
统一 API 服务，对接核心 task_branch 模块
"""

import sys
import os
import json
import time
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

# 加载 .env（直接运行 app.py 时也能读到 KNOWLEDGE_DB_PATH 等配置）
_env_file = Path(__file__).parent.parent / ".env"
if _env_file.exists():
    try:
        from dotenv import load_dotenv
        load_dotenv(_env_file)
    except ImportError:
        pass

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from task_branch.models import TaskStatus, BranchStatus, EvaluationResult, generate_id
from task_branch.storage import TaskStorage
from task_branch.adaptive_fork_policy import AdaptiveForkPolicy
from task_branch.incremental_evaluator import IncrementalEvaluator
from task_branch.smart_merger import SmartMerger
from task_branch.llm_config import get_default_model, get_provider_from_env, DEFAULT_MODELS
from task_branch.auto_merge_service import StorageAutoMergeMonitor, create_storage_auto_merge_monitor
from task_branch.knowledge_config import get_knowledge_db_path
from task_branch.knowledge_service import KnowledgeService
from task_branch.strategy_profiles import (
    get_strategy_profile,
    list_strategy_profiles,
    resolve_fork_policy_kwargs,
    resolve_merge_strategy,
)
from task_branch.strategy_tournament import StrategyTournament
from task_branch.weather_service import get_default_city
from task_branch.tool_registry import ToolRegistry
from task_branch.builtin_tools import register_builtin_tools
from task_branch.skill_loader import load_skill_plugins
from task_branch.skill_service import SkillService
from task_branch.execution_sandbox import exec_tools_enabled
from task_branch.mcp_client import MCPManager, load_mcp_tools, mcp_enabled
from task_branch.memory_fts import fts_enabled
from task_branch.telegram_gateway import TelegramBindingStorage, TelegramGateway, telegram_enabled
from task_branch.branch_chat_service import BranchChatSettings, run_branch_chat
from task_branch.scheduled_jobs import (
    ScheduledJobStorage,
    ScheduledTaskRunner,
    VALID_ACTIONS,
    SCHEDULE_CRON,
    SCHEDULE_INTERVAL,
    SCHEDULE_WEBHOOK,
)
from task_branch.scheduled_job_executor import ScheduledJobExecutor
from tools.knowledge_query import KnowledgeQuery

PROJECT_ROOT = Path(__file__).parent.parent
SKILLS_DIR = PROJECT_ROOT / "skills"

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

APP_DIR = Path(__file__).parent
STATIC_DIR = APP_DIR / "static"
DB_PATH = Path(os.getenv("TASK_BRANCH_DB_PATH", str(APP_DIR / "task_branch.db")))

from env_settings import (
    EDITABLE_FIELDS,
    get_editable_values,
    validate_and_prepare_updates,
    write_env_updates,
    ENV_PATH,
)
KNOWLEDGE_DB_PATH = get_knowledge_db_path()
_knowledge_query: Optional[KnowledgeQuery] = None

app = FastAPI(
    title="Task Branch Optimization",
    description="多路分叉任务优化系统",
    version="3.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

task_storage = TaskStorage(str(DB_PATH))
fork_policy = AdaptiveForkPolicy(
    max_depth=int(os.getenv("MAX_FORK_DEPTH", "0")),
    max_branches=int(os.getenv("MAX_BRANCHES", "999")),
)
evaluator = IncrementalEvaluator(str(DB_PATH))
merger = SmartMerger(str(DB_PATH))
knowledge_service = KnowledgeService(str(DB_PATH), get_knowledge_db_path())
strategy_tournament = StrategyTournament(task_storage)
auto_merge_monitor: Optional[StorageAutoMergeMonitor] = None
scheduled_job_storage = ScheduledJobStorage(str(DB_PATH))
scheduled_task_runner: Optional[ScheduledTaskRunner] = None
telegram_gateway: Optional[TelegramGateway] = None
telegram_bindings = TelegramBindingStorage(str(DB_PATH))
mcp_manager: Optional[MCPManager] = None
skill_service = SkillService(SKILLS_DIR)
tool_registry = ToolRegistry()
register_builtin_tools(tool_registry, knowledge_service, PROJECT_ROOT, skill_service)
_loaded_skills: List[str] = load_skill_plugins(tool_registry, SKILLS_DIR)
if mcp_enabled():
    mcp_manager = load_mcp_tools(tool_registry, PROJECT_ROOT)
if _loaded_skills:
    print(f"[Agent] Skill 插件已加载: {', '.join(_loaded_skills)}")
print(f"[Agent] 运行时工具共 {len(tool_registry.list_tools())} 个")
if exec_tools_enabled():
    print(f"[Exec] 执行层已启用，工作区: {PROJECT_ROOT}")


def agent_tools_enabled() -> bool:
    return os.getenv("AGENT_TOOLS_ENABLED", "true").lower() in ("1", "true", "yes")


def skill_auto_capture_enabled() -> bool:
    return os.getenv("SKILL_AUTO_CAPTURE", "true").lower() in ("1", "true", "yes")


def agent_passive_rag_enabled() -> bool:
    return os.getenv("AGENT_PASSIVE_RAG", "false").lower() in ("1", "true", "yes")


def build_branch_chat_settings() -> BranchChatSettings:
    return BranchChatSettings(
        agent_tools_enabled=agent_tools_enabled(),
        agent_passive_rag_enabled=agent_passive_rag_enabled(),
        default_model=get_default_model(),
    )


def scheduler_enabled() -> bool:
    return os.getenv("SCHEDULER_ENABLED", "true").lower() in ("1", "true", "yes")


def get_external_knowledge_query() -> Optional[KnowledgeQuery]:
    global _knowledge_query
    if _knowledge_query is None and Path(KNOWLEDGE_DB_PATH).exists():
        _knowledge_query = KnowledgeQuery(db_path=KNOWLEDGE_DB_PATH)
    return _knowledge_query


def _branch_label(branch) -> str:
    return branch.task_description or branch.id[:12]


async def _capture_skill_from_chat(branch, task_id: str, user_message: str, assistant_message: str) -> None:
    if not skill_auto_capture_enabled():
        return
    try:
        path = skill_service.try_capture_from_chat(
            branch_id=branch.id,
            task_id=task_id,
            task_label=_branch_label(branch),
            user_message=user_message,
            assistant_message=assistant_message,
        )
        if path:
            print(f"[Skill] 对话沉淀: {path.parent.name}")
    except Exception as exc:
        print(f"[Skill] 对话沉淀失败: {exc}")


async def _capture_skill_from_evaluation(branch, task_id: str, score: float, reasoning: str) -> None:
    if not skill_auto_capture_enabled():
        return
    try:
        path = skill_service.try_capture_from_evaluation(
            branch_id=branch.id,
            task_id=task_id,
            task_label=_branch_label(branch),
            score=score,
            reasoning=reasoning or "",
        )
        if path:
            print(f"[Skill] 评估沉淀: {path.parent.name}")
    except Exception as exc:
        print(f"[Skill] 评估沉淀失败: {exc}")


async def _capture_skill_from_merge(
    task_id: str,
    target_branch_id: str,
    merge_body: str,
    strategy: str,
    score: Optional[float],
) -> None:
    if not skill_auto_capture_enabled():
        return
    try:
        path = skill_service.try_capture_from_merge(
            task_id=task_id,
            target_branch_id=target_branch_id,
            merge_summary=merge_body,
            strategy=strategy,
            score=score,
        )
        if path:
            print(f"[Skill] 合并沉淀: {path.parent.name}")
    except Exception as exc:
        print(f"[Skill] 合并沉淀失败: {exc}")

# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class CreateTaskRequest(BaseModel):
    description: str = Field(..., min_length=1, max_length=2000)
    task_type: str = "general"
    max_branches: int = Field(default=3, ge=1, le=10)
    auto_fork: bool = True
    strategy_tournament: bool = False


class SendMessageRequest(BaseModel):
    message: str = Field(..., min_length=1)
    model: Optional[str] = None


class ForkBranchRequest(BaseModel):
    task_id: str
    branch_id: str
    reason: Optional[str] = None
    description: Optional[str] = None
    force: bool = True


class EvaluateBranchRequest(BaseModel):
    task_id: str


class MergeBranchesRequest(BaseModel):
    branch_ids: List[str] = Field(..., min_length=1)
    target_branch_id: Optional[str] = None
    strategy: str = "best"


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    mode: str = Field(default="keyword", pattern="^(keyword|semantic|hybrid)$")
    knowledge_type: Optional[str] = Field(default=None, pattern="^(pattern|anti-pattern)$")
    limit: int = Field(default=10, ge=1, le=50)
    min_confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class CreateScheduledJobRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    action: str = Field(..., pattern="^(branch_chat|evaluate_branch|run_tool)$")
    payload: Dict[str, Any] = Field(default_factory=dict)
    interval_seconds: int = Field(default=3600, ge=60, le=604800)
    enabled: bool = True
    run_immediately: bool = False
    schedule_type: str = Field(default=SCHEDULE_INTERVAL, pattern="^(interval|cron|webhook)$")
    cron_expr: Optional[str] = Field(default=None, max_length=120)
    webhook_token: Optional[str] = Field(default=None, max_length=64)


class UpdateScheduledJobRequest(BaseModel):
    enabled: Optional[bool] = None
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    interval_seconds: Optional[int] = Field(default=None, ge=60, le=604800)


async def _telegram_run_chat(*, chat_id: str, branch_id: str, message: str) -> Dict[str, Any]:
    branch = task_storage.get_branch(branch_id)
    if not branch:
        raise ValueError(f"分支不存在: {branch_id}")
    task_storage.add_chat_message(
        branch_id=branch_id,
        role="user",
        content=message,
        timestamp=time.time(),
    )
    chat = await run_branch_chat(
        branch=branch,
        message=message,
        task_storage=task_storage,
        knowledge_service=knowledge_service,
        tool_registry=tool_registry,
        settings=build_branch_chat_settings(),
        get_external_search=get_external_knowledge_query,
        user_already_persisted=True,
        project_root=PROJECT_ROOT,
    )
    assistant_content = chat["assistant_content"]
    task_storage.add_chat_message(
        branch_id=branch_id,
        role="assistant",
        content=assistant_content,
        timestamp=time.time(),
    )
    try:
        await knowledge_service.record_chat_insight(
            branch=branch,
            task_id=branch.task_id,
            user_message=message,
            assistant_message=assistant_content,
        )
    except Exception:
        pass
    await _capture_skill_from_chat(
        branch=branch,
        task_id=branch.task_id,
        user_message=message,
        assistant_message=assistant_content,
    )
    telegram_bindings.set_binding(chat_id, branch_id, branch.task_id)
    return {"assistant_content": assistant_content, "tools_used": chat.get("tools_used") or []}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def serialize_branch(branch) -> Dict[str, Any]:
    return {
        "branch_id": branch.id,
        "parent_branch_id": branch.parent_branch_id,
        "depth": branch.depth,
        "status": branch.status.value,
        "task_description": branch.task_description,
        "evaluation_score": getattr(branch, "evaluation_score", None),
        "cost": getattr(branch, "cost", 0) or 0,
        "created_at": getattr(branch, "created_at", None),
        "strategy_profile_id": getattr(branch, "strategy_profile_id", None),
        "strategy_name": (
            get_strategy_profile(getattr(branch, "strategy_profile_id", None)).name
            if getattr(branch, "strategy_profile_id", None)
            and get_strategy_profile(getattr(branch, "strategy_profile_id", None))
            else None
        ),
    }


def fork_policy_for_branch(branch) -> AdaptiveForkPolicy:
    """按分支绑定的策略配置构造分叉策略"""
    profile_id = getattr(branch, "strategy_profile_id", None)
    kwargs = resolve_fork_policy_kwargs(profile_id)
    if kwargs:
        return AdaptiveForkPolicy(**kwargs)
    return fork_policy


def serialize_task(task, branches=None) -> Dict[str, Any]:
    if branches is None:
        branches = task_storage.get_task_branches(task.id)
    return {
        "task_id": task.id,
        "description": task.description,
        "task_type": task.task_type,
        "status": task.status.value,
        "main_branch_id": task.main_branch_id,
        "created_at": task.created_at,
        "branch_count": len(branches),
        "branches": [serialize_branch(b) for b in branches],
        "tournament_mode": bool(getattr(task, "tournament_mode", False)),
        "winning_strategy_id": getattr(task, "winning_strategy_id", None),
        "winning_branch_id": getattr(task, "winning_branch_id", None),
    }


def _create_strategy_tournament_lanes(task_id: str, description: str) -> Dict[str, Any]:
    """创建策略锦标赛：meta 根 + 多套策略并行车道"""
    meta = task_storage.create_branch(
        task_id=task_id,
        parent_branch_id=None,
        depth=0,
        task_description=f"🏁 策略锦标赛 · {description}",
    )
    task_storage.update_task_main_branch(task_id, meta.id)

    lane_ids: List[str] = []
    all_branch_ids: List[str] = [meta.id]

    for profile in list_strategy_profiles():
        lane = task_storage.create_branch(
            task_id=task_id,
            parent_branch_id=meta.id,
            depth=1,
            task_description=f"⚡ {profile.name} · {description}",
            strategy_profile_id=profile.id,
        )
        lane_ids.append(lane.id)
        all_branch_ids.append(lane.id)

        for i in range(max(0, profile.initial_branches - 1)):
            child = task_storage.create_branch(
                task_id=task_id,
                parent_branch_id=lane.id,
                depth=2,
                task_description=f"{profile.name} · 探索 {i + 2}",
                strategy_profile_id=profile.id,
            )
            all_branch_ids.append(child.id)

    task_storage.set_task_tournament(task_id, enabled=True)
    return {
        "meta_branch_id": meta.id,
        "lane_branch_ids": lane_ids,
        "branch_ids": all_branch_ids,
        "recommended_branch_id": lane_ids[0] if lane_ids else meta.id,
    }


def get_knowledge_query_tool() -> KnowledgeQuery:
    global _knowledge_query
    path = get_knowledge_db_path()
    if _knowledge_query is None or _knowledge_query.db_path != path:
        _knowledge_query = KnowledgeQuery(db_path=path)
    return _knowledge_query


def run_knowledge_search(
    query: str,
    mode: str = "keyword",
    knowledge_type: Optional[str] = None,
    limit: int = 10,
    min_confidence: float = 0.0,
) -> Dict[str, Any]:
    db_path = get_knowledge_db_path()
    if not Path(db_path).exists():
        return {
            "query": query,
            "mode": mode,
            "results": [],
            "count": 0,
            "db_path": db_path,
            "db_exists": False,
            "message": "知识库文件不存在",
        }

    tool = get_knowledge_query_tool()
    if mode == "semantic":
        results = tool.semantic_search(
            query=query,
            knowledge_type=knowledge_type,
            limit=limit,
            min_confidence=min_confidence,
        )
    elif mode == "hybrid":
        results = tool.hybrid_search(
            query=query,
            knowledge_type=knowledge_type,
            limit=limit,
            min_confidence=min_confidence,
        )
    else:
        results = tool.keyword_search(
            query=query,
            knowledge_type=knowledge_type,
            limit=limit,
            min_confidence=min_confidence,
        )

    for record in results:
        tool.update_usage(record["id"])

    return {
        "query": query,
        "mode": mode,
        "results": results,
        "count": len(results),
        "db_path": db_path,
        "db_exists": True,
    }


def build_branch_tree(branches: List) -> List[Dict[str, Any]]:
    nodes: Dict[str, Dict[str, Any]] = {}
    for branch in branches:
        nodes[branch.id] = {**serialize_branch(branch), "children": []}

    roots: List[Dict[str, Any]] = []
    for branch in branches:
        node = nodes[branch.id]
        parent_id = branch.parent_branch_id
        if parent_id and parent_id in nodes:
            nodes[parent_id]["children"].append(node)
        else:
            roots.append(node)
    return roots


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------

@app.on_event("startup")
async def startup_event():
    global auto_merge_monitor, scheduled_task_runner, telegram_gateway
    enabled = os.getenv("AUTO_MERGE_ENABLED", "true").lower() in ("1", "true", "yes")
    auto_merge_monitor = create_storage_auto_merge_monitor(task_storage, merger)
    if enabled:
        for task in task_storage.get_all_tasks():
            if task.status == TaskStatus.RUNNING:
                auto_merge_monitor.register_task(task.id)
        await auto_merge_monitor.start()
    else:
        print("[AutoMerge] 已通过 AUTO_MERGE_ENABLED=false 禁用")

    if scheduler_enabled():
        executor = ScheduledJobExecutor(
            task_storage=task_storage,
            knowledge_service=knowledge_service,
            tool_registry=tool_registry,
            evaluator=evaluator,
            chat_settings=build_branch_chat_settings,
            get_external_search=get_external_knowledge_query,
            record_chat_insight=knowledge_service.record_chat_insight,
            record_evaluation_insights=knowledge_service.record_evaluation_insights,
            project_root=PROJECT_ROOT,
        )
        tick = int(os.getenv("SCHEDULER_TICK_SECONDS", "15"))
        scheduled_task_runner = ScheduledTaskRunner(
            scheduled_job_storage,
            executor,
            tick_seconds=tick,
        )
        await scheduled_task_runner.start()
    else:
        print("[Scheduler] 已通过 SCHEDULER_ENABLED=false 禁用")

    if telegram_enabled():
        token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        default_branch = os.getenv("TELEGRAM_DEFAULT_BRANCH_ID", "").strip() or None
        telegram_gateway = TelegramGateway(
            token=token,
            binding_storage=telegram_bindings,
            default_branch_id=default_branch,
            run_branch_chat=_telegram_run_chat,
        )
        await telegram_gateway.start()
    else:
        print("[Telegram] 未配置 TELEGRAM_BOT_TOKEN，网关未启动")


@app.on_event("shutdown")
async def shutdown_event():
    if auto_merge_monitor:
        await auto_merge_monitor.stop()
    if scheduled_task_runner:
        await scheduled_task_runner.stop()
    if telegram_gateway:
        await telegram_gateway.stop()
    if mcp_manager:
        mcp_manager.shutdown()


# ---------------------------------------------------------------------------
# Static & config
# ---------------------------------------------------------------------------

@app.get("/")
async def root():
    index_path = STATIC_DIR / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return {"message": "Task Branch Optimization API", "docs": "/api/docs"}


@app.get("/api/health")
async def health_check():
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "version": "3.0.0",
        "components": {
            "storage": "active",
            "fork_policy": "active",
            "evaluator": "active",
            "merger": "active",
            "auto_merge_service": (
                "active" if auto_merge_monitor and auto_merge_monitor._running else "inactive"
            ),
            "knowledge_service": "active",
            "knowledge_db": "ready" if Path(KNOWLEDGE_DB_PATH).exists() else "missing",
            "mcp": "active" if mcp_manager and mcp_manager.sessions else "inactive",
            "telegram": (
                "active" if telegram_gateway and telegram_gateway.is_running else "inactive"
            ),
            "scheduler": (
                "active" if scheduled_task_runner and scheduled_task_runner.is_running else "inactive"
            ),
            "memory_fts": "active" if fts_enabled() else "unavailable",
        },
        "knowledge_db_path": KNOWLEDGE_DB_PATH,
    }


@app.get("/api/config")
async def get_config():
    provider = get_provider_from_env()
    providers = []
    if provider:
        providers.append({
            "id": provider,
            "name": provider.upper(),
            "model": DEFAULT_MODELS.get(provider, get_default_model()),
        })
    return {
        "default_model": get_default_model(),
        "active_provider": provider,
        "providers": providers,
        "merge_strategies": [
            {"id": "best", "name": "最优分支", "description": "取源分支中评分最高者写入目标分支"},
            {"id": "partial", "name": "部分融合", "description": "提取各源分支优点，融合写入目标分支（类似 git merge）"},
            {"id": "fusion", "name": "完全融合", "description": "LLM 综合所有源分支生成新方案写入目标分支"},
        ],
        "fork_mode": "git",
        "max_fork_depth": fork_policy.max_depth,
        "unlimited_fork": fork_policy.max_depth <= 0,
        "task_types": [
            {"id": "general", "name": "通用任务"},
            {"id": "code_optimization", "name": "代码优化"},
            {"id": "doc_generation", "name": "文档生成"},
            {"id": "data_analysis", "name": "数据分析"},
        ],
        "knowledge_db_path": KNOWLEDGE_DB_PATH,
        "knowledge_db_exists": Path(KNOWLEDGE_DB_PATH).exists(),
        "auto_merge_enabled": os.getenv("AUTO_MERGE_ENABLED", "true").lower() in ("1", "true", "yes"),
        "auto_merge_interval": int(os.getenv("AUTO_MERGE_INTERVAL", "30")),
        "knowledge_search_modes": [
            {"id": "keyword", "name": "关键词"},
            {"id": "semantic", "name": "语义"},
            {"id": "hybrid", "name": "混合"},
        ],
        "strategy_profiles": [p.to_dict() for p in list_strategy_profiles()],
        "strategy_tournament_enabled": True,
        "weather_default_city": get_default_city(),
        "agent_tools_enabled": agent_tools_enabled(),
        "agent_max_tool_rounds": int(os.getenv("AGENT_MAX_TOOL_ROUNDS", "5")),
        "agent_tools_count": len(tool_registry.list_tools()),
        "agent_skills_loaded": _loaded_skills,
        "exec_tools_enabled": exec_tools_enabled(),
        "skill_auto_capture": skill_auto_capture_enabled(),
        "skill_packages_count": len(skill_service.list_packages()),
        "skills_dir": str(SKILLS_DIR),
        "scheduler_enabled": scheduler_enabled(),
        "scheduler_tick_seconds": int(os.getenv("SCHEDULER_TICK_SECONDS", "15")),
        "scheduled_jobs_count": len(scheduled_job_storage.list_jobs()),
        "scheduled_job_actions": [
            {"id": "branch_chat", "name": "分支对话", "description": "定时向指定分支发送消息并由 AI 回复"},
            {"id": "evaluate_branch", "name": "分支评估", "description": "定时评估分支质量并更新评分"},
            {"id": "run_tool", "name": "运行工具", "description": "定时调用 Agent 工具（天气/搜索/GitHub 等）"},
        ],
        "schedule_types": [
            {"id": SCHEDULE_INTERVAL, "name": "固定间隔", "description": "每 N 秒执行一次"},
            {"id": SCHEDULE_CRON, "name": "Cron 表达式", "description": "标准 5 段 cron，如 0 9 * * *"},
            {"id": SCHEDULE_WEBHOOK, "name": "Webhook 触发", "description": "仅通过 HTTP POST 触发"},
        ],
        "memory_fts_enabled": fts_enabled(),
        "mcp_enabled": mcp_enabled(),
        "mcp_servers": (mcp_manager.status() if mcp_manager else {"enabled": False, "servers": []}),
        "telegram_enabled": telegram_enabled(),
        "telegram_running": bool(telegram_gateway and telegram_gateway.is_running),
        "telegram_default_branch_id": os.getenv("TELEGRAM_DEFAULT_BRANCH_ID", "").strip() or None,
        "auto_merge_strategy": os.getenv("AUTO_MERGE_STRATEGY", "partial"),
        "env_file_exists": ENV_PATH.exists(),
        "env_file_path": str(ENV_PATH),
        "editable_fields": EDITABLE_FIELDS,
        "editable_values": get_editable_values(),
    }


def apply_runtime_config(env_updates: Dict[str, str]) -> List[str]:
    """将部分配置即时应用到当前进程（无需重启）。"""
    global KNOWLEDGE_DB_PATH, _knowledge_query
    applied: List[str] = []
    for key, val in env_updates.items():
        os.environ[key] = val
    if "MAX_FORK_DEPTH" in env_updates:
        fork_policy.max_depth = int(os.getenv("MAX_FORK_DEPTH", "0"))
        applied.append("MAX_FORK_DEPTH")
    if "MAX_BRANCHES" in env_updates:
        fork_policy.max_branches = int(os.getenv("MAX_BRANCHES", "999"))
        applied.append("MAX_BRANCHES")
    if "KNOWLEDGE_DB_PATH" in env_updates:
        KNOWLEDGE_DB_PATH = get_knowledge_db_path()
        _knowledge_query = None
        applied.append("KNOWLEDGE_DB_PATH")
    for key in (
        "LITELLM_MODEL",
        "LLM_MODEL",
        "WEATHER_DEFAULT_CITY",
        "AGENT_TOOLS_ENABLED",
        "AGENT_MAX_TOOL_ROUNDS",
        "AGENT_PASSIVE_RAG",
        "SKILL_AUTO_CAPTURE",
        "TELEGRAM_DEFAULT_BRANCH_ID",
    ):
        if key in env_updates and key not in applied:
            applied.append(key)
    return applied


class ConfigUpdateRequest(BaseModel):
    updates: Dict[str, Any] = Field(default_factory=dict)


@app.patch("/api/config")
async def patch_config(body: ConfigUpdateRequest):
    if not body.updates:
        raise HTTPException(status_code=400, detail="updates 不能为空")
    try:
        env_updates, hot_keys, restart_keys = validate_and_prepare_updates(body.updates)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    write_env_updates(env_updates)
    applied = apply_runtime_config(env_updates)
    still_restart = [k for k in restart_keys if k not in applied]

    message = "配置已保存到 .env"
    if applied:
        message += f"，已即时生效: {', '.join(applied)}"
    if still_restart:
        message += f"；需重启服务: {', '.join(still_restart)}"

    config = await get_config()
    return {
        "message": message,
        "applied": applied,
        "restart_required": still_restart,
        "config": config,
    }


@app.get("/api/tools")
async def list_runtime_tools():
    """列出 Web UI 运行时可用工具（内置 + skills/ 插件）"""
    return {
        "count": len(tool_registry.list_tools()),
        "tools": tool_registry.list_tools(),
        "skills_loaded": _loaded_skills,
        "skills_dir": str(SKILLS_DIR),
        "enabled": agent_tools_enabled(),
        "exec_tools_enabled": exec_tools_enabled(),
    }


@app.get("/api/skills")
async def list_skill_packages():
    """列出 skills/ 目录下的 Skill 包（Python 插件 + SKILL.md）"""
    packages = skill_service.list_packages()
    return {
        "count": len(packages),
        "packages": [p.to_dict() for p in packages],
        "generated_dir": str(skill_service.generated_dir),
        "auto_capture": skill_auto_capture_enabled(),
    }


@app.get("/api/mcp")
async def get_mcp_status():
    if not mcp_manager:
        return {"enabled": mcp_enabled(), "servers": [], "registered_tools": []}
    return mcp_manager.status()


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------

@app.post("/api/tasks")
async def create_task(request: CreateTaskRequest):
    task = task_storage.create_task(
        description=request.description,
        task_type=request.task_type,
    )

    if request.strategy_tournament:
        tour = _create_strategy_tournament_lanes(task.id, request.description)
        task_storage.update_task_status(task.id, TaskStatus.RUNNING)
        if auto_merge_monitor:
            auto_merge_monitor.register_task(task.id)
        return {
            "task_id": task.id,
            "main_branch_id": tour["meta_branch_id"],
            "branch_ids": tour["branch_ids"],
            "strategy_lanes": tour["lane_branch_ids"],
            "recommended_branch_id": tour["recommended_branch_id"],
            "tournament_mode": True,
            "message": "策略锦标赛已创建：三套 Fork/Merge 配置并行试跑",
        }

    main_branch = task_storage.create_branch(
        task_id=task.id,
        parent_branch_id=None,
        depth=0,
        task_description=request.description,
    )
    task_storage.update_task_main_branch(task.id, main_branch.id)

    created_branches = [main_branch]
    if request.auto_fork and request.max_branches > 1:
        labels = ["策略 A", "策略 B", "策略 C", "策略 D", "策略 E"]
        for i in range(request.max_branches - 1):
            label = labels[i] if i < len(labels) else f"分支 {i + 1}"
            child = task_storage.create_branch(
                task_id=task.id,
                parent_branch_id=main_branch.id,
                depth=1,
                task_description=f"{request.description} ({label})",
            )
            created_branches.append(child)

    task_storage.update_task_status(task.id, TaskStatus.RUNNING)

    if auto_merge_monitor:
        auto_merge_monitor.register_task(task.id)

    return {
        "task_id": task.id,
        "main_branch_id": main_branch.id,
        "branch_ids": [b.id for b in created_branches],
        "message": "任务创建成功",
    }


@app.get("/api/tasks")
async def list_tasks(
    q: Optional[str] = Query(default=None, max_length=200),
    limit: int = Query(default=100, ge=1, le=200),
):
    query = (q or "").strip()
    if query:
        tasks = task_storage.search_tasks(query, limit=limit)
    else:
        tasks = task_storage.get_all_tasks()
    return {
        "tasks": [serialize_task(t) for t in tasks],
        "query": query or None,
        "count": len(tasks),
    }


@app.get("/api/knowledge/search")
async def knowledge_search_get(
    q: str = Query(..., min_length=1, max_length=500),
    mode: str = Query(default="keyword", pattern="^(keyword|semantic|hybrid)$"),
    knowledge_type: Optional[str] = Query(default=None, pattern="^(pattern|anti-pattern)$"),
    limit: int = Query(default=10, ge=1, le=50),
    min_confidence: float = Query(default=0.0, ge=0.0, le=1.0),
):
    return run_knowledge_search(
        query=q.strip(),
        mode=mode,
        knowledge_type=knowledge_type,
        limit=limit,
        min_confidence=min_confidence,
    )


@app.post("/api/knowledge/search")
async def knowledge_search_post(request: KnowledgeSearchRequest):
    return run_knowledge_search(
        query=request.query.strip(),
        mode=request.mode,
        knowledge_type=request.knowledge_type,
        limit=request.limit,
        min_confidence=request.min_confidence,
    )


@app.get("/api/weather")
async def get_weather(city: str = Query(default="", max_length=80)):
    """查询城市实时天气（Open-Meteo，无需 API Key）"""
    query = city.strip() or get_default_city()
    return await weather_service.get_weather(query)


@app.get("/api/tasks/{task_id}")
async def get_task(task_id: str):
    task = task_storage.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return serialize_task(task)


@app.get("/api/tasks/{task_id}/tree")
async def get_task_tree(task_id: str):
    task = task_storage.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    branches = task_storage.get_task_branches(task_id)
    own_counts = task_storage.get_own_message_counts(task_id)
    branch_rows = []
    for b in branches:
        row = serialize_branch(b)
        row["own_message_count"] = own_counts.get(b.id, 0)
        row["effective_message_count"] = len(task_storage.get_effective_chat_history(b.id))
        branch_rows.append(row)
    nodes = build_branch_tree(branches)
    count_by_id = {r["branch_id"]: r["effective_message_count"] for r in branch_rows}

    def apply_counts(node):
        node["effective_message_count"] = count_by_id.get(node["branch_id"], 0)
        node["own_message_count"] = own_counts.get(node["branch_id"], 0)
        for child in node.get("children", []):
            apply_counts(child)

    for root in nodes:
        apply_counts(root)

    return {
        "task_id": task_id,
        "tree": nodes,
        "branches": branch_rows,
    }


@app.delete("/api/tasks/{task_id}")
async def delete_task(task_id: str):
    task = task_storage.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    task_storage.delete_task(task_id)
    if auto_merge_monitor:
        auto_merge_monitor.unregister_task(task_id)
    return {"message": "任务已删除", "task_id": task_id}


@app.delete("/api/branches/{branch_id}")
async def delete_branch(branch_id: str):
    branch = task_storage.get_branch(branch_id)
    if not branch:
        raise HTTPException(status_code=404, detail="分支不存在")
    if branch.depth == 0:
        raise HTTPException(status_code=400, detail="不能删除主分支（根分支）")
    task_storage.delete_branch(branch_id)
    return {
        "message": "分支已删除",
        "branch_id": branch_id,
        "task_id": branch.task_id,
    }


# ---------------------------------------------------------------------------
# Branches
# ---------------------------------------------------------------------------

@app.post("/api/branches/fork")
async def fork_branch(request: ForkBranchRequest):
    parent = task_storage.get_branch(request.branch_id)
    if not parent:
        raise HTTPException(status_code=404, detail="分支不存在")

    branch_policy = fork_policy_for_branch(parent)

    if not request.force and branch_policy.max_depth > 0 and parent.depth >= branch_policy.max_depth:
        return {
            "success": False,
            "reason": "max_depth_reached",
            "message": f"当前策略已达最大深度 ({branch_policy.max_depth})，请使用手动分叉",
            "confidence": 1.0,
        }

    if not request.force:
        if parent.evaluation is None and getattr(parent, "evaluation_score", None) is not None:
            parent.evaluation = EvaluationResult(
                score=parent.evaluation_score,
                confidence=0.6,
                reasoning="基于已存储评分",
                milestones=[],
                should_stop=False,
            )
        decision = await branch_policy.should_fork(parent)
        if not decision.should_fork:
            return {
                "success": False,
                "reason": decision.reason,
                "message": _fork_reason_message(decision.reason),
                "confidence": decision.confidence,
            }

    label = request.description or request.reason or f"分叉分支 D{parent.depth + 1}"
    profile_id = getattr(parent, "strategy_profile_id", None)
    new_branch = task_storage.create_branch(
        task_id=request.task_id,
        parent_branch_id=request.branch_id,
        depth=parent.depth + 1,
        task_description=label,
        strategy_profile_id=profile_id,
    )

    # 分叉时注入兄弟分支洞察到知识库（跨分支共享）
    sibling_insights = knowledge_service.get_sibling_insights(task_storage, parent)
    if sibling_insights:
        for insight in sibling_insights[:3]:
            await knowledge_service.save_knowledge(
                content=f"[分叉继承] {insight}",
                knowledge_type="pattern",
                confidence=0.6,
                source_task_id=request.task_id,
                source_branch_id=new_branch.id,
            )

    return {
        "success": True,
        "branch_id": new_branch.id,
        "parent_branch_id": request.branch_id,
        "depth": new_branch.depth,
        "message": "分叉成功",
        "decision": {"should_fork": True, "confidence": 1.0, "reason": "manual_fork"},
    }


def _fork_reason_message(reason: str) -> str:
    messages = {
        "no_evaluation": "请先评估分支，或使用手动分叉",
        "max_depth_reached": "已达最大分叉深度",
        "budget_exceeded": "预算已超限",
        "confidence_high": "分支置信度已足够高，无需分叉",
        "llm_error": "LLM 决策失败，请使用手动分叉",
    }
    return messages.get(reason, reason)


def _format_merge_commit(sources: List, result: Dict[str, Any], strategy: str) -> str:
    names = ", ".join(b.task_description or b.id[:8] for b in sources)
    artifact = result.get("merged_artifact") or ""
    if isinstance(artifact, dict):
        artifact = json.dumps(artifact, ensure_ascii=False, indent=2)
    explanation = result.get("explanation") or ""
    return (
        f"## 🔀 Git 式合并提交\n\n"
        f"**合并自:** {names}\n\n"
        f"**策略:** {strategy}\n\n"
        f"**说明:** {explanation}\n\n"
        f"---\n\n"
        f"{artifact}".strip()
    )


@app.post("/api/tasks/{task_id}/merge")
async def merge_task_branches(task_id: str, request: MergeBranchesRequest):
    task = task_storage.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")

    target_id = request.target_branch_id or task.main_branch_id
    target = task_storage.get_branch(target_id) if target_id else None
    if not target or target.task_id != task_id:
        raise HTTPException(status_code=400, detail="合并目标分支无效")

    source_ids = [bid for bid in request.branch_ids if bid != target_id]
    if not source_ids:
        raise HTTPException(status_code=400, detail="请勾选要合并的源分支（不能与目标分支相同）")

    sources = []
    for branch_id in source_ids:
        branch = task_storage.get_branch(branch_id)
        if branch and branch.task_id == task_id:
            sources.append(branch)

    if not sources:
        raise HTTPException(status_code=404, detail="未找到可合并的源分支")

    profile_id = getattr(target, "strategy_profile_id", None)
    if not profile_id and sources:
        profile_id = getattr(sources[0], "strategy_profile_id", None)
    merge_strategy = resolve_merge_strategy(profile_id, request.strategy)

    result = await merger.merge_branches(sources, strategy=merge_strategy)
    merge_body = _format_merge_commit(sources, result, merge_strategy)
    merge_ts = time.time()
    task_storage.add_chat_message(
        branch_id=target_id,
        role="assistant",
        content=merge_body,
        timestamp=merge_ts,
    )

    if task.status != TaskStatus.RUNNING:
        task_storage.update_task_status(task_id, TaskStatus.RUNNING)

    await _capture_skill_from_merge(
        task_id=task_id,
        target_branch_id=target_id,
        merge_body=merge_body,
        strategy=merge_strategy,
        score=result.get("score"),
    )

    return {
        "task_id": task_id,
        "target_branch_id": target_id,
        "merged_source_ids": [b.id for b in sources],
        "merge_result": {
            "strategy": result.get("strategy", merge_strategy),
            "merged_artifact": result.get("merged_artifact"),
            "explanation": result.get("explanation"),
            "score": result.get("score"),
            "merge_commit_at": merge_ts,
        },
        "message": f"已合并 {len(sources)} 个分支到「{target.task_description}」",
    }


@app.post("/api/branches/{branch_id}/evaluate")
async def evaluate_branch(branch_id: str, request: EvaluateBranchRequest):
    branch = task_storage.get_branch(branch_id)
    if not branch:
        raise HTTPException(status_code=404, detail="分支不存在")

    chat_history = task_storage.get_effective_chat_history(branch_id)
    milestone = {
        "name": "对话里程碑评估",
        "description": f"基于 {len(chat_history)} 条对话记录（含继承）",
        "artifact": {
            "type": "chat",
            "messages": chat_history[-20:],
        },
    }
    result = await evaluator.evaluate_milestone(branch, milestone)

    task_storage.update_branch_evaluation(branch_id, result.score)
    if result.should_stop:
        task_storage.update_branch_status(branch_id, BranchStatus.PRUNED)
    else:
        task_storage.update_branch_status(branch_id, BranchStatus.COMPLETED)

    await knowledge_service.record_evaluation_insights(
        branch=branch,
        task_id=request.task_id,
        score=result.score,
        reasoning=result.reasoning or "",
        should_stop=result.should_stop,
    )

    await _capture_skill_from_evaluation(
        branch=branch,
        task_id=request.task_id,
        score=result.score,
        reasoning=result.reasoning or "",
    )

    tournament_ranking = None
    task = task_storage.get_task(request.task_id)
    if task and getattr(task, "tournament_mode", False):
        tournament_ranking = strategy_tournament.rank_lanes(request.task_id)

    return {
        "branch_id": branch_id,
        "evaluation": {
            "score": result.score,
            "confidence": result.confidence,
            "reasoning": result.reasoning,
            "should_stop": result.should_stop,
            "milestones_reached": getattr(result, "milestones_reached", []),
            "issues_found": getattr(result, "issues_found", []),
            "recommendations": getattr(result, "recommendations", []),
        },
        "strategy_ranking": tournament_ranking,
    }


# ---------------------------------------------------------------------------
# Strategy tournament
# ---------------------------------------------------------------------------

@app.get("/api/tasks/{task_id}/strategy-ranking")
async def get_strategy_ranking(task_id: str):
    task = task_storage.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    if not getattr(task, "tournament_mode", False):
        raise HTTPException(status_code=400, detail="此任务未启用策略锦标赛")

    ranking = strategy_tournament.rank_lanes(task_id)
    winner = ranking[0] if ranking else None
    return {
        "task_id": task_id,
        "ranking": ranking,
        "winner": winner,
        "winning_strategy_id": getattr(task, "winning_strategy_id", None),
        "profiles": strategy_tournament.list_profiles_for_api(),
    }


@app.post("/api/tasks/{task_id}/strategy-tournament/promote")
async def promote_strategy_winner(
    task_id: str,
    strategy_id: Optional[str] = Query(default=None),
):
    """将最优策略车道合并晋升到 meta 主分支"""
    task = task_storage.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    if not getattr(task, "tournament_mode", False):
        raise HTTPException(status_code=400, detail="此任务未启用策略锦标赛")

    ranking = strategy_tournament.rank_lanes(task_id)
    if not ranking:
        raise HTTPException(status_code=400, detail="没有可晋升的策略车道")

    chosen = ranking[0]
    if strategy_id:
        for row in ranking:
            if row["strategy_id"] == strategy_id:
                chosen = row
                break

    meta_id = task.main_branch_id
    if not meta_id:
        raise HTTPException(status_code=400, detail="缺少 meta 主分支")

    source_branch = task_storage.get_branch(chosen["best_branch_id"])
    lane_branch = task_storage.get_branch(chosen["lane_branch_id"])
    if not source_branch or not lane_branch:
        raise HTTPException(status_code=404, detail="策略分支不存在")

    merge_strategy = chosen.get("merge_strategy") or "partial"
    result = await merger.merge_branches([source_branch], strategy=merge_strategy)
    score_line = f" · 最高评估 {chosen['max_score']}" if chosen.get("max_score") is not None else ""
    merge_body = (
        f"## 🏆 策略锦标赛 · 最优策略晋升\n\n"
        f"**选中策略:** {chosen['strategy_name']} ({chosen['strategy_id']})\n\n"
        f"**综合分:** {chosen['composite_score']}{score_line}\n\n"
        f"**合并策略:** {merge_strategy}\n\n"
        f"**来源分支:** {source_branch.task_description}\n\n"
        f"---\n\n"
        f"{result.get('merged_artifact') or result.get('explanation') or ''}"
    ).strip()

    merge_ts = time.time()
    task_storage.add_chat_message(
        branch_id=meta_id,
        role="assistant",
        content=merge_body,
        timestamp=merge_ts,
    )
    task_storage.set_tournament_winner(
        task_id,
        strategy_id=chosen["strategy_id"],
        branch_id=chosen["lane_branch_id"],
    )

    await _capture_skill_from_merge(
        task_id=task_id,
        target_branch_id=meta_id,
        merge_body=merge_body,
        strategy=merge_strategy,
        score=chosen.get("max_score"),
    )

    return {
        "task_id": task_id,
        "promoted_strategy": chosen,
        "meta_branch_id": meta_id,
        "merge_result": result,
        "message": f"已将「{chosen['strategy_name']}」晋升到主分支",
    }


# ---------------------------------------------------------------------------
# Scheduled jobs
# ---------------------------------------------------------------------------

@app.get("/api/scheduled-jobs")
async def list_scheduled_jobs():
    jobs = scheduled_job_storage.list_jobs()
    return {
        "count": len(jobs),
        "jobs": [j.to_dict() for j in jobs],
        "scheduler_running": bool(scheduled_task_runner and scheduled_task_runner.is_running),
        "actions": list(VALID_ACTIONS),
    }


@app.post("/api/scheduled-jobs")
async def create_scheduled_job(request: CreateScheduledJobRequest):
    if request.action not in VALID_ACTIONS:
        raise HTTPException(status_code=400, detail=f"不支持的动作: {request.action}")

    payload = request.payload or {}
    if request.action == "branch_chat":
        if not payload.get("branch_id") or not (payload.get("message") or "").strip():
            raise HTTPException(status_code=400, detail="branch_chat 需要 payload.branch_id 与 payload.message")
    elif request.action == "evaluate_branch":
        if not payload.get("branch_id"):
            raise HTTPException(status_code=400, detail="evaluate_branch 需要 payload.branch_id")
    elif request.action == "run_tool":
        if not payload.get("tool_name"):
            raise HTTPException(status_code=400, detail="run_tool 需要 payload.tool_name")

    if request.schedule_type == SCHEDULE_CRON and not (request.cron_expr or "").strip():
        raise HTTPException(status_code=400, detail="cron 调度需要 cron_expr")

    try:
        job = scheduled_job_storage.create(
            name=request.name,
            action=request.action,
            payload=payload,
            interval_seconds=request.interval_seconds,
            enabled=request.enabled,
            run_immediately=request.run_immediately,
            schedule_type=request.schedule_type,
            cron_expr=(request.cron_expr or "").strip() or None,
            webhook_token=(request.webhook_token or "").strip() or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {"job": job.to_dict(), "message": "定时任务已创建"}


@app.patch("/api/scheduled-jobs/{job_id}")
async def update_scheduled_job(job_id: str, request: UpdateScheduledJobRequest):
    job = scheduled_job_storage.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="定时任务不存在")

    if request.enabled is not None:
        job = scheduled_job_storage.set_enabled(job_id, request.enabled)
    return {"job": job.to_dict() if job else None}


@app.delete("/api/scheduled-jobs/{job_id}")
async def delete_scheduled_job(job_id: str):
    if not scheduled_job_storage.delete(job_id):
        raise HTTPException(status_code=404, detail="定时任务不存在")
    return {"message": "已删除"}


@app.post("/api/scheduled-jobs/{job_id}/run")
async def run_scheduled_job_now(job_id: str):
    if not scheduled_task_runner:
        raise HTTPException(status_code=503, detail="定时任务调度器未启用")
    result = await scheduled_task_runner.run_now(job_id)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error", "执行失败"))
    job = scheduled_job_storage.get(job_id)
    return {"result": result, "job": job.to_dict() if job else None}


@app.post("/api/webhooks/jobs/{webhook_token}")
async def trigger_scheduled_job_webhook(webhook_token: str):
    """Webhook 触发定时任务（schedule_type=webhook 或带 token 的任务）"""
    if not scheduled_task_runner:
        raise HTTPException(status_code=503, detail="定时任务调度器未启用")
    result = await scheduled_task_runner.trigger_webhook(webhook_token)
    if not result.get("ok"):
        raise HTTPException(status_code=404, detail=result.get("error", "触发失败"))
    job = scheduled_job_storage.get_by_webhook_token(webhook_token)
    return {"result": result, "job": job.to_dict() if job else None}


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------

@app.get("/api/branches/{branch_id}/chat")
async def get_branch_chat(branch_id: str):
    branch = task_storage.get_branch(branch_id)
    if not branch:
        raise HTTPException(status_code=404, detail="分支不存在")
    messages = task_storage.get_effective_chat_history(branch_id)
    inherited_count = sum(1 for m in messages if m.get("inherited"))
    return {
        "branch_id": branch_id,
        "messages": messages,
        "inherited_count": inherited_count,
        "own_count": len(messages) - inherited_count,
    }


@app.delete("/api/branches/{branch_id}/chat")
async def clear_branch_chat(branch_id: str):
    branch = task_storage.get_branch(branch_id)
    if not branch:
        raise HTTPException(status_code=404, detail="分支不存在")
    task_storage.clear_chat_history(branch_id)
    return {
        "branch_id": branch_id,
        "message": "已清空此分支新增的对话（继承自父分支的内容保留）",
    }


@app.post("/api/branches/{branch_id}/chat")
async def send_branch_message(branch_id: str, request: SendMessageRequest):
    branch = task_storage.get_branch(branch_id)
    if not branch:
        raise HTTPException(status_code=404, detail="分支不存在")

    user_timestamp = time.time()
    task_storage.add_chat_message(
        branch_id=branch_id,
        role="user",
        content=request.message,
        timestamp=user_timestamp,
    )

    chat = await run_branch_chat(
        branch=branch,
        message=request.message,
        task_storage=task_storage,
        knowledge_service=knowledge_service,
        tool_registry=tool_registry,
        settings=build_branch_chat_settings(),
        get_external_search=get_external_knowledge_query,
        model=request.model,
        user_already_persisted=True,
        project_root=PROJECT_ROOT,
    )

    assistant_content = chat["assistant_content"]
    assistant_timestamp = time.time()
    task_storage.add_chat_message(
        branch_id=branch_id,
        role="assistant",
        content=assistant_content,
        timestamp=assistant_timestamp,
    )

    try:
        await knowledge_service.record_chat_insight(
            branch=branch,
            task_id=branch.task_id,
            user_message=request.message,
            assistant_message=assistant_content,
        )
    except Exception:
        pass

    await _capture_skill_from_chat(
        branch=branch,
        task_id=branch.task_id,
        user_message=request.message,
        assistant_message=assistant_content,
    )

    return {
        "branch_id": branch_id,
        "message": {
            "role": "assistant",
            "content": assistant_content,
            "timestamp": assistant_timestamp,
        },
        "tools_used": chat.get("tools_used") or [],
        "knowledge_used": chat.get("knowledge_used") or {},
    }


if __name__ == "__main__":
    import uvicorn

    print("Task Branch Optimization Web UI")
    print("  访问: http://localhost:8000")
    print("  文档: http://localhost:8000/api/docs")
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        reload_dirs=[str(APP_DIR)],
    )
