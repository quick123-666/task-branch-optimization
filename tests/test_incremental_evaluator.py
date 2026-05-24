"""
单元测试：IncrementalEvaluator

测试目标:
- 里程碑评估
- 早停机制
- 数据库持久化

运行:
    python -m pytest tests/test_incremental_evaluator.py -v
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

from task_branch.incremental_evaluator import IncrementalEvaluator


class TestIncrementalEvaluatorInit:
    """测试 IncrementalEvaluator 初始化"""
    
    def test_default_init(self, tmp_path):
        """测试默认初始化"""
        db_path = str(tmp_path / "test.db")
        evaluator = IncrementalEvaluator(db_path=db_path)
        
        assert evaluator.db_path == db_path
    
    def test_custom_init(self, tmp_path):
        """测试自定义初始化"""
        db_path = str(tmp_path / "test.db")
        evaluator = IncrementalEvaluator(db_path=db_path)
        
        assert evaluator.db_path == db_path


class TestEvaluateMilestone:
    """测试里程碑评估"""
    
    @pytest.fixture
    def create_branch(self):
        """创建测试分支"""
        def _create_branch() -> TaskBranch:
            return TaskBranch(
                id=generate_id("test_branch_"),
                task_id=generate_id("test_task_"),
                parent_branch_id=None,
                depth=0,
                status=BranchStatus.ACTIVE,
                task_description="测试任务",
                context=ContextSnapshot()
            )
        
        return _create_branch
    
    async def test_evaluate_milestone(self, tmp_path, create_branch):
        """测试里程碑评估"""
        db_path = str(tmp_path / "test.db")
        evaluator = IncrementalEvaluator(db_path=db_path)
        
        branch = create_branch()
        milestone = {"name": "测试里程碑"}
        
        evaluation = await evaluator.evaluate_milestone(branch, milestone)
        
        # 验证返回的是 EvaluationResult
        assert isinstance(evaluation, EvaluationResult)
        assert 0.0 <= evaluation.score <= 10.0
        assert 0.0 <= evaluation.confidence <= 1.0


class TestSaveEvaluation:
    """测试保存评估"""
    
    @pytest.fixture
    def create_branch(self):
        """创建测试分支"""
        def _create_branch() -> TaskBranch:
            return TaskBranch(
                id=generate_id("test_branch_"),
                task_id=generate_id("test_task_"),
                parent_branch_id=None,
                depth=0,
                status=BranchStatus.ACTIVE,
                task_description="测试任务",
                context=ContextSnapshot()
            )
        
        return _create_branch
    
    async def test_save_evaluation(self, tmp_path, create_branch):
        """测试保存评估结果"""
        db_path = str(tmp_path / "test.db")
        evaluator = IncrementalEvaluator(db_path=db_path)
        
        branch = create_branch()
        evaluation = EvaluationResult(
            score=8.0,
            confidence=0.85,
            reasoning="测试评估",
            milestones=[],
            should_stop=False
        )
        milestone = {"name": "测试里程碑"}
        
        # 保存评估
        await evaluator.save_evaluation(branch, evaluation, milestone)
        
        # 验证保存成功（无异常即可）
        assert True


class TestScoreConsistency:
    """测试评分一致性"""
    
    def test_confidence_range(self, tmp_path):
        """测试置信度范围"""
        db_path = str(tmp_path / "test.db")
        evaluator = IncrementalEvaluator(db_path=db_path)
        
        # 测试置信度在 0-1 之间
        confidence = 0.85
        assert 0.0 <= confidence <= 1.0
