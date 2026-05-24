"""策略锦标赛：多套 Fork/Merge 配置并行试跑，按评分选最优"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from .models import BranchStatus, TaskBranch
from .storage import TaskStorage
from .strategy_profiles import get_strategy_profile, list_strategy_profiles


class StrategyTournament:
    """策略车道排名与晋升"""

    def __init__(self, storage: TaskStorage):
        self.storage = storage

    def get_lane_roots(self, task_id: str) -> List[TaskBranch]:
        """深度 1 且带 strategy_profile_id 的分支 = 策略车道根"""
        branches = self.storage.get_task_branches(task_id)
        return [
            b for b in branches
            if b.depth == 1 and getattr(b, "strategy_profile_id", None)
        ]

    def _subtree_ids(self, root_id: str, branches: List[TaskBranch]) -> Set[str]:
        by_parent: Dict[Optional[str], List[TaskBranch]] = {}
        for b in branches:
            by_parent.setdefault(b.parent_branch_id, []).append(b)

        out: Set[str] = set()
        stack = [root_id]
        while stack:
            cur = stack.pop()
            if cur in out:
                continue
            out.add(cur)
            for child in by_parent.get(cur, []):
                stack.append(child.id)
        return out

    def rank_lanes(self, task_id: str) -> List[Dict[str, Any]]:
        """对各策略车道打分排序"""
        branches = self.storage.get_task_branches(task_id)
        by_id = {b.id: b for b in branches}
        lanes = self.get_lane_roots(task_id)

        ranking: List[Dict[str, Any]] = []
        for lane in lanes:
            profile = get_strategy_profile(getattr(lane, "strategy_profile_id", None))
            subtree = self._subtree_ids(lane.id, branches)
            subtree_branches = [by_id[bid] for bid in subtree if bid in by_id]

            scored = [
                b for b in subtree_branches
                if b.evaluation_score is not None
            ]
            max_score = max((b.evaluation_score for b in scored), default=None)
            avg_score = (
                sum(b.evaluation_score for b in scored) / len(scored)
                if scored else None
            )
            completed = sum(
                1 for b in subtree_branches
                if b.status in (BranchStatus.COMPLETED, BranchStatus.PRUNED)
            )
            msg_total = sum(
                len(self.storage.get_chat_history(b.id))
                for b in subtree_branches
            )

            # 综合分：最高评估为主，完成度与对话量为辅
            composite = 0.0
            if max_score is not None:
                composite = max_score
                if avg_score is not None:
                    composite = max_score * 0.7 + avg_score * 0.3
                composite += min(completed, 5) * 0.05
                composite += min(msg_total, 20) * 0.02
            else:
                composite = min(msg_total, 10) * 0.1

            best_branch = None
            if scored:
                best_branch = max(scored, key=lambda b: b.evaluation_score or 0)

            ranking.append({
                "strategy_id": profile.id if profile else lane.strategy_profile_id,
                "strategy_name": profile.name if profile else lane.strategy_profile_id,
                "strategy_description": profile.description if profile else "",
                "merge_strategy": profile.merge_strategy if profile else "partial",
                "lane_branch_id": lane.id,
                "lane_description": lane.task_description,
                "branch_count": len(subtree_branches),
                "evaluated_count": len(scored),
                "max_score": max_score,
                "avg_score": round(avg_score, 2) if avg_score is not None else None,
                "composite_score": round(composite, 2),
                "best_branch_id": best_branch.id if best_branch else lane.id,
                "message_count": msg_total,
            })

        ranking.sort(
            key=lambda x: (x["composite_score"], x["max_score"] or 0),
            reverse=True,
        )
        for i, row in enumerate(ranking, 1):
            row["rank"] = i
        return ranking

    def get_winner(self, task_id: str) -> Optional[Dict[str, Any]]:
        ranking = self.rank_lanes(task_id)
        return ranking[0] if ranking else None

    def list_profiles_for_api(self) -> List[Dict[str, Any]]:
        return [p.to_dict() for p in list_strategy_profiles()]
