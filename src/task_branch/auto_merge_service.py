"""
Task Branch Optimization v2.0 - 自动合并服务
实现智能自动合并机制

触发条件：
1. 所有分支已完成或已剪枝
2. 或达到时间限制
3. 或评分阈值达到
"""

import asyncio
import json
import os
import time
from typing import Callable, Dict, List, Optional, Awaitable

from task_branch.models import (
    Task,
    TaskBranch,
    TaskStatus,
    BranchStatus,
)
from task_branch.smart_merger import SmartMerger
from task_branch.incremental_evaluator import IncrementalEvaluator
from task_branch.storage import TaskStorage


class AutoMergeService:
    """自动合并服务"""
    
    def __init__(
        self,
        db_path: str,
        merge_strategy: str = "partial",
        auto_merge_delay: int = 30,  # 自动合并延迟（秒）
        min_branches: int = 2,       # 最少分支数
        score_threshold: float = 8.0  # 评分阈值
    ):
        """
        初始化自动合并服务
        
        Args:
            db_path: 数据库路径
            merge_strategy: 合并策略
            auto_merge_delay: 自动合并延迟（秒）
            min_branches: 最少分支数才触发合并
            score_threshold: 评分阈值（达到此分数自动合并）
        """
        self.db_path = db_path
        self.merge_strategy = merge_strategy
        self.auto_merge_delay = auto_merge_delay
        self.min_branches = min_branches
        self.score_threshold = score_threshold
        
        self.merger = SmartMerger(db_path)
        self.evaluator = IncrementalEvaluator(db_path)
        
        # 任务监控状态
        self.monitored_tasks: Dict[str, Dict] = {}
    
    async def start_monitoring(
        self,
        task_id: str,
        tasks_storage: Dict[str, Task],
        branches_storage: Dict[str, TaskBranch],
        on_merge_complete: Optional[callable] = None
    ):
        """
        开始监控任务，自动触发合并
        
        Args:
            task_id: 任务 ID
            tasks_storage: 任务存储
            branches_storage: 分支存储
            on_merge_complete: 合并完成回调
        """
        self.monitored_tasks[task_id] = {
            "start_time": time.time(),
            "tasks_storage": tasks_storage,
            "branches_storage": branches_storage,
            "on_merge_complete": on_merge_complete,
            "last_check": time.time()
        }
        
        # 启动后台监控任务
        asyncio.create_task(self._monitor_task(task_id))
    
    async def _monitor_task(self, task_id: str):
        """
        监控任务状态，决定是否触发自动合并
        """
        while task_id in self.monitored_tasks:
            try:
                monitor_info = self.monitored_tasks[task_id]
                task = monitor_info["tasks_storage"].get(task_id)
                
                if not task or task.status == TaskStatus.COMPLETED:
                    # 任务已完成或不存在，停止监控
                    del self.monitored_tasks[task_id]
                    break
                
                # 检查是否应该自动合并
                should_merge, reason = await self._should_auto_merge(task, monitor_info)
                
                if should_merge:
                    print(f"[AutoMerge] 触发自动合并: {reason}")
                    await self._execute_auto_merge(task_id, reason)
                    del self.monitored_tasks[task_id]
                    break
                
                # 等待下一次检查
                await asyncio.sleep(5)
                
            except Exception as e:
                print(f"[AutoMerge] 监控错误: {e}")
                await asyncio.sleep(10)
    
    async def _should_auto_merge(
        self,
        task: Task,
        monitor_info: Dict
    ) -> tuple[bool, str]:
        """
        判断是否应该触发自动合并
        
        Returns:
            (should_merge, reason)
        """
        branches = task.branches
        active_branches = [b for b in branches if b.status == BranchStatus.ACTIVE]
        completed_branches = [b for b in branches if b.status == BranchStatus.COMPLETED]
        pruned_branches = [b for b in branches if b.status == BranchStatus.PRUNED]
        
        # 条件 1: 所有分支都已完成或已剪枝
        if len(active_branches) == 0 and len(completed_branches) >= self.min_branches:
            return True, f"所有分支已完成（{len(completed_branches)} 个完成，{len(pruned_branches)} 个剪枝）"
        
        # 条件 2: 超过时间限制
        elapsed_time = time.time() - monitor_info["start_time"]
        if elapsed_time > self.auto_merge_delay * 2:  # 给予额外时间
            if len(completed_branches) >= self.min_branches:
                return True, f"超过时间限制（{elapsed_time:.0f}秒），合并 {len(completed_branches)} 个分支"
        
        # 条件 3: 评分达到阈值
        if completed_branches:
            max_score = max(
                (b.evaluation.score if b.evaluation else 0) 
                for b in completed_branches
            )
            if max_score >= self.score_threshold:
                return True, f"评分达到阈值（{max_score:.1f} >= {self.score_threshold}）"
        
        # 条件 4: 大部分分支已完成（超过 80%）
        if len(completed_branches) >= len(branches) * 0.8 and len(completed_branches) >= self.min_branches:
            return True, f"大部分分支已完成（{len(completed_branches)}/{len(branches)}）"
        
        return False, ""
    
    async def _execute_auto_merge(self, task_id: str, reason: str):
        """
        执行自动合并
        """
        monitor_info = self.monitored_tasks.get(task_id)
        if not monitor_info:
            return
        
        task = monitor_info["tasks_storage"].get(task_id)
        if not task:
            return
        
        # 获取可合并的分支（活跃 + 已完成）
        mergeable_branches = [
            b for b in task.branches
            if b.status in [BranchStatus.ACTIVE, BranchStatus.COMPLETED]
        ]
        
        if not mergeable_branches:
            print(f"[AutoMerge] 没有可合并的分支")
            return
        
        print(f"[AutoMerge] 开始合并 {len(mergeable_branches)} 个分支...")
        
        try:
            # 执行合并
            merge_result = await self.merger.merge_branches(
                branches=mergeable_branches,
                strategy=self.merge_strategy
            )
            
            # 更新任务状态
            task.status = TaskStatus.COMPLETED
            task.final_artifact = merge_result
            task.merged_branch_ids = [b.id for b in mergeable_branches]
            task.completed_at = time.time()
            
            # 标记分支为已合并
            for branch in mergeable_branches:
                branch.status = BranchStatus.MERGED
            
            print(f"[AutoMerge] 合并完成！")
            print(f"[AutoMerge] 策略: {self.merge_strategy}")
            print(f"[AutoMerge] 结果: {merge_result.get('merged_artifact', '')[:200]}...")
            
            # 回调通知
            if monitor_info.get("on_merge_complete"):
                await monitor_info["on_merge_complete"](task_id, merge_result)
            
        except Exception as e:
            print(f"[AutoMerge] 合并失败: {e}")
    
    def stop_monitoring(self, task_id: str):
        """停止监控任务"""
        if task_id in self.monitored_tasks:
            del self.monitored_tasks[task_id]


# ==================== 集成到 FastAPI ====================

def create_auto_merge_service():
    """创建自动合并服务实例"""
    return AutoMergeService(
        db_path="task_branch.db",
        merge_strategy="partial",
        auto_merge_delay=30,
        min_branches=2,
        score_threshold=8.0
    )


# 全局实例
auto_merge_service = None


def get_auto_merge_service():
    """获取自动合并服务实例"""
    global auto_merge_service
    if auto_merge_service is None:
        auto_merge_service = create_auto_merge_service()
    return auto_merge_service


class StorageAutoMergeMonitor:
    """
    基于 TaskStorage 的后台自动合并监控（适配 Web UI app.py）。

    Git 式合并：将符合条件的源分支合并到任务主分支，不删除源分支。
    """

    def __init__(
        self,
        storage: TaskStorage,
        merger: SmartMerger,
        merge_strategy: str = "partial",
        check_interval: int = 30,
        min_branches: int = 2,
        score_threshold: float = 8.0,
        time_limit_sec: int = 600,
        on_merge_complete: Optional[Callable[[str, Dict], Awaitable[None]]] = None,
    ):
        self.storage = storage
        self.merger = merger
        self.merge_strategy = merge_strategy
        self.check_interval = check_interval
        self.min_branches = min_branches
        self.score_threshold = score_threshold
        self.time_limit_sec = time_limit_sec
        self.on_merge_complete = on_merge_complete

        self._running = False
        self._loop_task: Optional[asyncio.Task] = None
        self._task_started_at: Dict[str, float] = {}
        self._merged_tasks: set[str] = set()

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._loop_task = asyncio.create_task(self._monitor_loop())
        print(f"[AutoMerge] 监控已启动 (interval={self.check_interval}s)")

    async def stop(self) -> None:
        self._running = False
        if self._loop_task:
            self._loop_task.cancel()
            try:
                await self._loop_task
            except asyncio.CancelledError:
                pass
            self._loop_task = None
        print("[AutoMerge] 监控已停止")

    def register_task(self, task_id: str) -> None:
        """新建任务时注册，用于计时触发"""
        self._task_started_at[task_id] = time.time()

    def unregister_task(self, task_id: str) -> None:
        self._task_started_at.pop(task_id, None)
        self._merged_tasks.discard(task_id)

    async def _monitor_loop(self) -> None:
        while self._running:
            try:
                await self._check_all_tasks()
            except Exception as exc:
                print(f"[AutoMerge] 监控循环错误: {exc}")
            await asyncio.sleep(self.check_interval)

    async def _check_all_tasks(self) -> None:
        for task in self.storage.get_all_tasks():
            if task.id in self._merged_tasks:
                continue
            if task.status != TaskStatus.RUNNING:
                continue

            branches = self.storage.get_task_branches(task.id)
            if len(branches) < self.min_branches:
                continue

            should_merge, reason, target_id, source_ids = self._should_auto_merge(task, branches)
            if should_merge and target_id and source_ids:
                print(f"[AutoMerge] 任务 {task.id[:12]}… 触发: {reason}")
                await self._execute_git_merge(task.id, target_id, source_ids, reason)

    def _should_auto_merge(
        self,
        task: Task,
        branches: List[TaskBranch],
    ) -> tuple[bool, str, Optional[str], List[str]]:
        target_id = task.main_branch_id
        if not target_id:
            roots = [b for b in branches if b.depth == 0]
            target_id = roots[0].id if roots else None
        if not target_id:
            return False, "", None, []

        non_main = [b for b in branches if b.id != target_id]
        if len(non_main) < self.min_branches - 1:
            return False, "", target_id, []

        active = [b for b in non_main if b.status == BranchStatus.ACTIVE]
        completed = [
            b for b in non_main
            if b.status in (BranchStatus.COMPLETED, BranchStatus.PRUNED)
        ]
        scored = [b for b in non_main if b.evaluation_score is not None]

        # 条件 1: 非主分支全部完成/剪枝
        if not active and len(completed) >= self.min_branches - 1:
            source_ids = [b.id for b in completed]
            return True, f"所有探索分支已结束 ({len(completed)} 个)", target_id, source_ids

        # 条件 2: 任一分支评分达阈值
        high = [b for b in scored if (b.evaluation_score or 0) >= self.score_threshold]
        if high:
            best = max(high, key=lambda b: b.evaluation_score or 0)
            source_ids = [b.id for b in completed] or [best.id]
            source_ids = [sid for sid in source_ids if sid != target_id]
            if source_ids:
                return True, f"评分达阈值 ({best.evaluation_score:.1f})", target_id, source_ids

        # 条件 3: 超时且多数分支已评估
        started = self._task_started_at.get(task.id, time.time())
        elapsed = time.time() - started
        if elapsed >= self.time_limit_sec and len(completed) >= self.min_branches - 1:
            source_ids = [b.id for b in completed if b.id != target_id]
            if source_ids:
                return True, f"超时 {elapsed:.0f}s，合并已完成分支", target_id, source_ids

        # 条件 4: 80% 非主分支已完成
        if non_main and len(completed) >= len(non_main) * 0.8 and len(completed) >= self.min_branches - 1:
            source_ids = [b.id for b in completed if b.id != target_id]
            if source_ids:
                return True, f"多数分支已完成 ({len(completed)}/{len(non_main)})", target_id, source_ids

        return False, "", target_id, []

    async def _execute_git_merge(
        self,
        task_id: str,
        target_id: str,
        source_ids: List[str],
        reason: str,
    ) -> None:
        sources = []
        for bid in source_ids:
            if bid == target_id:
                continue
            branch = self.storage.get_branch(bid)
            if branch and branch.task_id == task_id:
                sources.append(branch)

        if not sources:
            return

        target = self.storage.get_branch(target_id)
        if not target:
            return

        try:
            result = await self.merger.merge_branches(sources, strategy=self.merge_strategy)
            merge_body = self._format_merge_commit(sources, result, self.merge_strategy, reason)
            self.storage.add_chat_message(
                branch_id=target_id,
                role="assistant",
                content=merge_body,
                timestamp=time.time(),
            )
            self._merged_tasks.add(task_id)
            print(f"[AutoMerge] 已合并 {len(sources)} 个分支 → {target.task_description}")

            if self.on_merge_complete:
                await self.on_merge_complete(
                    task_id,
                    {
                        "target_branch_id": target_id,
                        "source_ids": [b.id for b in sources],
                        "reason": reason,
                        "result": result,
                    },
                )
        except Exception as exc:
            print(f"[AutoMerge] 合并失败: {exc}")

    @staticmethod
    def _format_merge_commit(
        sources: List[TaskBranch],
        result: Dict,
        strategy: str,
        reason: str,
    ) -> str:
        names = ", ".join(b.task_description or b.id[:8] for b in sources)
        artifact = result.get("merged_artifact") or ""
        if isinstance(artifact, dict):
            artifact = json.dumps(artifact, ensure_ascii=False, indent=2)
        explanation = result.get("explanation") or ""
        return (
            f"## 🤖 自动合并提交\n\n"
            f"**触发原因:** {reason}\n\n"
            f"**合并自:** {names}\n\n"
            f"**策略:** {strategy}\n\n"
            f"**说明:** {explanation}\n\n"
            f"---\n\n"
            f"{artifact}".strip()
        )


def create_storage_auto_merge_monitor(
    storage: TaskStorage,
    merger: SmartMerger,
) -> StorageAutoMergeMonitor:
    return StorageAutoMergeMonitor(
        storage=storage,
        merger=merger,
        merge_strategy=os.getenv("AUTO_MERGE_STRATEGY", "partial"),
        check_interval=int(os.getenv("AUTO_MERGE_INTERVAL", "30")),
        min_branches=int(os.getenv("AUTO_MERGE_MIN_BRANCHES", "2")),
        score_threshold=float(os.getenv("AUTO_MERGE_SCORE_THRESHOLD", "8.0")),
        time_limit_sec=int(os.getenv("AUTO_MERGE_TIME_LIMIT", os.getenv("TIME_LIMIT", "600"))),
    )
