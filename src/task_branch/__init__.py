"""
Task Branch Optimization v2.0

多路分叉任务优化框架 - 公共 API 导出
"""

from task_branch.models import (
    Task,
    TaskBranch,
    TaskStatus,
    BranchStatus,
    EvaluationResult,
    EvaluationCriteria,
    ContextSnapshot,
    Fact,
    Budget,
    ForkDecision,
    MergeStrategy,
    generate_id,
)
from task_branch.adaptive_fork_policy import AdaptiveForkPolicy
from task_branch.incremental_evaluator import IncrementalEvaluator
from task_branch.smart_merger import SmartMerger
from task_branch.context_manager import ContextManager
from task_branch.storage import TaskStorage
from task_branch.llm_config import get_default_model

__all__ = [
    "Task",
    "TaskBranch",
    "TaskStatus",
    "BranchStatus",
    "EvaluationResult",
    "EvaluationCriteria",
    "ContextSnapshot",
    "Fact",
    "Budget",
    "ForkDecision",
    "MergeStrategy",
    "generate_id",
    "AdaptiveForkPolicy",
    "IncrementalEvaluator",
    "SmartMerger",
    "ContextManager",
    "TaskStorage",
    "get_default_model",
]

__version__ = "2.0.0"
