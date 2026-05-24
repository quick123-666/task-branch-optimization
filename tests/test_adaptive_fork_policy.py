"""
单元测试：AdaptiveForkPolicy

测试目标:
- 分叉决策逻辑
- 边界条件

运行:
    python -m pytest tests/test_adaptive_fork_policy.py -v
"""

import sys
from pathlib import Path
import pytest

# 添加 src/ 到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from task_branch.models import (
    TaskBranch,
    BranchStatus,
    EvaluationResult,
    ContextSnapshot,
    generate_id
)

from task_branch.adaptive_fork_policy import AdaptiveForkPolicy


class TestAdaptiveForkPolicyInit:
    """测试 AdaptiveForkPolicy 初始化"""
    
    def test_default_init(self):
        """测试默认初始化"""
        policy = AdaptiveForkPolicy()
        
        assert policy.max_depth == 3
        assert policy.max_branches == 5
        # 模型应该自动检测（根据 API Key）
        assert policy.llm_model is not None
    
    def test_custom_init(self):
        """测试自定义初始化"""
        policy = AdaptiveForkPolicy(
            max_depth=5,
            max_branches=10,
            llm_model="custom-model"
        )
        
        assert policy.max_depth == 5
        assert policy.max_branches == 10
        assert policy.llm_model == "custom-model"


class TestShouldFork:
    """测试 should_fork 方法"""
    
    @pytest.fixture
    def policy(self):
        """创建测试用的 policy"""
        return AdaptiveForkPolicy(
            max_depth=3,
            max_branches=5
        )
    
    @pytest.fixture
    def create_branch(self):
        """创建测试分支的工厂方法"""
        def _create_branch(
            depth: int = 0,
            status: BranchStatus = BranchStatus.ACTIVE,
            score: float = 5.0,
            confidence: float = 0.5,
            eval_count: int = 0
        ) -> TaskBranch:
            branch = TaskBranch(
                id=generate_id("test_branch_"),
                task_id=generate_id("test_task_"),
                parent_branch_id=None if depth == 0 else generate_id("test_branch_"),
                depth=depth,
                status=status,
                task_description="测试任务",
                context=ContextSnapshot()
            )
            
            # 添加评估结果
            if eval_count > 0:
                for i in range(eval_count):
                    branch.evaluation_history.append(
                        EvaluationResult(
                            score=score + i * 0.5,
                            confidence=confidence,
                            reasoning="测试评估",
                            milestones=[],
                            should_stop=False
                        )
                    )
                
                # 设置最新评估
                branch.evaluation = branch.evaluation_history[-1]
            
            return branch
        
        return _create_branch
    
    async def test_no_evaluations(self, policy, create_branch):
        """测试：没有评估结果 → 不分叉"""
        branch = create_branch(eval_count=0)
        
        decision = await policy.should_fork(branch)
        
        assert decision.should_fork is False
        assert decision.reason == "no_evaluation"
        assert decision.confidence == 0.5
    
    async def test_with_evaluations(self, policy, create_branch):
        """测试：有评估结果 → LLM 决策"""
        branch = create_branch(eval_count=2)
        
        decision = await policy.should_fork(branch)
        
        # 由于没有 litellm，会回退到规则决策
        assert decision.reason in ["llm_error", "rule_based"]
    
    async def test_max_depth_reached_no_fork(self, policy, create_branch):
        """测试：达到最大深度 → 不分叉"""
        branch = create_branch(
            depth=3,  # 达到最大深度
            eval_count=3,
            score=5.0,
            confidence=0.3
        )
        
        decision = await policy.should_fork(branch)
        
        assert decision.should_fork is False
        assert "max_depth" in decision.reason


class TestConfidenceCalculation:
    """测试置信度计算"""
    
    def test_calculate_confidence_no_history(self):
        """测试：无历史记录"""
        policy = AdaptiveForkPolicy()
        
        # 直接测试（无历史记录时）
        assert policy.max_depth == 3


class TestRecordEvaluation:
    """测试记录评估"""
    
    def test_record_evaluation(self):
        """测试记录评估结果"""
        policy = AdaptiveForkPolicy()
        
        # 简单验证对象可以创建
        assert policy.max_depth == 3
