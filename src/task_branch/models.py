"""
数据模型定义

定义所有核心数据结构，供其他模块使用。
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from enum import Enum
from datetime import datetime


class KnowledgeType(str, Enum):
    """知识类型"""
    PATTERN = "pattern"          # 成功模式
    ANTI_PATTERN = "anti-pattern"  # 失败教训


class ForkReason(str, Enum):
    """分叉原因"""
    MAX_DEPTH_REACHED = "max_depth_reached"
    BUDGET_EXCEEDED = "budget_exceeded"
    CONFIDENCE_HIGH = "confidence_high"
    LLM_DECISION = "llm_decision"
    USER_REQUEST = "user_request"


class MergeStrategy(str, Enum):
    """合并策略"""
    BEST = "best"          # 选最优分支
    PARTIAL = "partial"    # 部分合并（提取优秀部分）
    FUSION = "fusion"      # 融合（LLM 辅助融合所有优点）


class TaskStatus(str, Enum):
    """任务状态"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class BranchStatus(str, Enum):
    """分支状态"""
    ACTIVE = "active"
    COMPLETED = "completed"
    FAILED = "failed"
    MERGED = "merged"
    PRUNED = "pruned"


@dataclass
class Fact:
    """已验证的事实"""
    content: str
    confidence: float
    source_branch_id: str
    created_at: float = field(default_factory=lambda: datetime.now().timestamp())


@dataclass
class ContextSnapshot:
    """上下文快照（分层）"""
    # 私有上下文（不共享）
    private: Dict = field(default_factory=lambda: {"messages": [], "artifacts": []})
    
    # 共享上下文（所有分支可访问）
    shared: Dict = field(default_factory=lambda: {
        "facts": [],        # 已验证的事实
        "constraints": [],  # 约束条件
        "avoid": []         # 避免的方案
    })
    
    # 继承上下文（从父分支继承）
    inherited: Dict = field(default_factory=lambda: {
        "parent_facts": [],      # 父分支发现的事实
        "sibling_insights": []   # 兄弟分支的洞察
    })


@dataclass
class EvaluationCriteria:
    """评估标准"""
    correctness: float      # 正确性 (0-10)
    completeness: float     # 完整性 (0-10)
    efficiency: float       # 效率 (0-10)
    maintainability: float  # 可维护性 (0-10)  # 修复拼写
    
    def calculate_score(self, weights: Optional[Dict[str, float]] = None) -> float:
        """计算加权得分"""
        if weights is None:
            weights = {
                "correctness": 0.4,
                "completeness": 0.3,
                "efficiency": 0.2,
                "maintainability": 0.1
            }
        
        return (
            self.correctness * weights["correctness"] +
            self.completeness * weights["completeness"] +
            self.efficiency * weights["efficiency"] +
            self.maintainability * weights["maintainability"]
        )


@dataclass
class EvaluationResult:
    """评估结果"""
    score: float
    confidence: float
    reasoning: str
    milestones: List[Dict]
    should_stop: bool
    evaluated_at: float = field(default_factory=lambda: datetime.now().timestamp())


@dataclass
class ForkDecision:
    """分叉决策"""
    should_fork: bool
    reason: str
    max_branches: int
    confidence: float


@dataclass
class Budget:
    """预算"""
    cost_limit: float       # 成本限制（美元）
    token_limit: int        # Token 限制
    time_limit: int         # 时间限制（秒）


@dataclass
class TaskBranch:
    """任务分支"""
    id: str
    task_id: str
    parent_branch_id: Optional[str]
    depth: int
    status: BranchStatus
    
    task_description: str
    context: ContextSnapshot
    
    evaluation: Optional[EvaluationResult] = None
    evaluation_history: List[EvaluationResult] = field(default_factory=list)
    
    artifacts: List[Dict] = field(default_factory=list)
    steps: List[Dict] = field(default_factory=list)
    
    cost: float = 0.0
    total_tokens: int = 0
    start_time: float = field(default_factory=lambda: datetime.now().timestamp())
    
    budget: Budget = field(default_factory=lambda: Budget(
        cost_limit=1.0,       # 降低默认成本限制
        token_limit=10000,    # 降低默认 Token 限制
        time_limit=600         # 降低默认时间限制（10 分钟）
    ))
    
    max_depth: int = 3
    max_branches: int = 5


@dataclass
class Task:
    """任务"""
    id: str
    description: str
    task_type: str
    status: TaskStatus
    
    branches: List[TaskBranch] = field(default_factory=list)
    main_branch_id: Optional[str] = None
    
    created_at: float = field(default_factory=lambda: datetime.now().timestamp())
    completed_at: Optional[float] = None
    
    final_artifact: Optional[Dict] = None
    merged_branch_ids: List[str] = field(default_factory=list)


@dataclass
class KnowledgeRecord:
    """知识记录（数据库 branch_knowledge 表）"""
    id: str
    knowledge_type: KnowledgeType
    content: str
    confidence: float
    source_task_id: Optional[str]
    source_branch_id: Optional[str]
    tags: List[str] = field(default_factory=list)
    embedding: Optional[List[float]] = None
    used_count: int = 0
    last_used_at: Optional[float] = None
    created_at: float = field(default_factory=lambda: datetime.now().timestamp())


@dataclass
class EvaluationRecord:
    """评估记录（数据库 branch_evaluations 表）"""
    id: str
    task_id: str
    branch_id: str
    score: float
    confidence: float
    reasoning: str
    milestones: List[Dict]
    execution_time: int
    cost: float
    tokens: int
    created_at: float = field(default_factory=lambda: datetime.now().timestamp())


@dataclass
class MergeRecord:
    """合并记录（数据库 branch_merges 表）"""
    id: str
    task_id: str
    merged_branch_ids: List[str]
    merge_strategy: MergeStrategy
    final_artifact: Dict
    created_at: float = field(default_factory=lambda: datetime.now().timestamp())


@dataclass
class TaskTypeAnalytics:
    """任务类型聚合（数据库 task_type_analytics 表）"""
    task_type: str
    avg_score: float
    best_score: float
    worst_score: float
    success_rate: float
    avg_cost: float
    common_failures: List[str] = field(default_factory=list)
    sample_size: int = 0
    last_updated: float = field(default_factory=lambda: datetime.now().timestamp())


def generate_id(prefix: str = "") -> str:
    """生成唯一 ID"""
    import uuid
    return f"{prefix}{uuid.uuid4().hex}" if prefix else uuid.uuid4().hex


def current_timestamp() -> float:
    """当前时间戳"""
    return datetime.now().timestamp()
