"""策略配置预设 — 用于策略分支（Fork/Merge 参数并行对比）"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class StrategyProfile:
    id: str
    name: str
    description: str
    max_fork_depth: int
    max_branches: int
    merge_strategy: str
    initial_branches: int
    fork_confidence_threshold: float = 0.7
    auto_merge_strategy: str = "partial"

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "max_fork_depth": self.max_fork_depth,
            "max_branches": self.max_branches,
            "merge_strategy": self.merge_strategy,
            "initial_branches": self.initial_branches,
            "fork_confidence_threshold": self.fork_confidence_threshold,
            "auto_merge_strategy": self.auto_merge_strategy,
        }


# 三套默认策略：激进 / 稳健 / 快速
DEFAULT_STRATEGY_PROFILES: List[StrategyProfile] = [
    StrategyProfile(
        id="aggressive",
        name="激进探索",
        description="无限分叉 + 完全融合合并，适合复杂开放问题",
        max_fork_depth=0,
        max_branches=8,
        merge_strategy="fusion",
        initial_branches=4,
        fork_confidence_threshold=0.85,
        auto_merge_strategy="fusion",
    ),
    StrategyProfile(
        id="balanced",
        name="稳健平衡",
        description="适度分叉 + 部分融合，通用默认",
        max_fork_depth=3,
        max_branches=5,
        merge_strategy="partial",
        initial_branches=3,
        fork_confidence_threshold=0.7,
        auto_merge_strategy="partial",
    ),
    StrategyProfile(
        id="fast",
        name="快速收敛",
        description="浅层分叉 + 取最优分支，适合时间紧的任务",
        max_fork_depth=2,
        max_branches=3,
        merge_strategy="best",
        initial_branches=2,
        fork_confidence_threshold=0.6,
        auto_merge_strategy="best",
    ),
]

_PROFILE_INDEX: Dict[str, StrategyProfile] = {
    p.id: p for p in DEFAULT_STRATEGY_PROFILES
}


def list_strategy_profiles() -> List[StrategyProfile]:
    return list(DEFAULT_STRATEGY_PROFILES)


def get_strategy_profile(profile_id: Optional[str]) -> Optional[StrategyProfile]:
    if not profile_id:
        return None
    return _PROFILE_INDEX.get(profile_id)


def resolve_fork_policy_kwargs(profile_id: Optional[str]) -> Dict:
    """供 AdaptiveForkPolicy 使用的参数"""
    profile = get_strategy_profile(profile_id)
    if not profile:
        return {}
    return {
        "max_depth": profile.max_fork_depth,
        "max_branches": profile.max_branches,
    }


def resolve_merge_strategy(profile_id: Optional[str], fallback: str = "partial") -> str:
    profile = get_strategy_profile(profile_id)
    return profile.merge_strategy if profile else fallback
