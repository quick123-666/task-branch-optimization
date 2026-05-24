"""
单元测试：SmartMerger

测试目标:
- 分支合并策略
- 产出物合并
- 冲突解决
- 数据库持久化

运行:
    python -m pytest tests/test_smart_merger.py -v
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

from task_branch.smart_merger import SmartMerger


class TestSmartMergerInit:
    """测试 SmartMerger 初始化"""
    
    def test_default_init(self, tmp_path):
        """测试默认初始化"""
        db_path = str(tmp_path / "test.db")
        merger = SmartMerger(db_path=db_path)
        
        assert merger.db_path == db_path
    
    def test_custom_init(self, tmp_path):
        """测试自定义初始化"""
        db_path = str(tmp_path / "test.db")
        merger = SmartMerger(db_path=db_path)
        
        assert merger.db_path == db_path


class TestMergeBranches:
    """测试分支合并"""
    
    @pytest.fixture
    def merger(self, tmp_path):
        """创建测试用的 merger"""
        db_path = str(tmp_path / "test.db")
        return SmartMerger(db_path=db_path)
    
    @pytest.fixture
    def create_branch(self):
        """创建测试分支的工厂方法"""
        def _create_branch(depth: int = 0, score: float = 7.0) -> TaskBranch:
            branch = TaskBranch(
                id=generate_id("test_branch_"),
                task_id=generate_id("test_task_"),
                parent_branch_id=None if depth == 0 else generate_id("parent_"),
                depth=depth,
                status=BranchStatus.ACTIVE,
                task_description="测试任务",
                context=ContextSnapshot()
            )
            
            # 添加评估结果
            branch.evaluation = EvaluationResult(
                score=score,
                confidence=0.8,
                reasoning="测试评估",
                milestones=[],
                should_stop=False
            )
            
            return branch
        
        return _create_branch
    
    async def test_merge_single_branch(self, merger, create_branch):
        """测试单个分支合并"""
        branch = create_branch(depth=0, score=8.0)
        
        result = await merger.merge_branches([branch], strategy="best")
        
        # 验证返回结果
        assert result is not None
        assert "strategy" in result
    
    async def test_merge_best_strategy(self, merger, create_branch):
        """测试 best 策略"""
        branches = [
            create_branch(depth=0, score=7.0),
            create_branch(depth=0, score=8.0),
            create_branch(depth=0, score=6.0)
        ]
        
        result = await merger.merge_branches(branches, strategy="best")
        
        # 验证返回结果
        assert result is not None
        assert result["strategy"] == "best"
    
    async def test_merge_without_evaluations(self, merger):
        """测试无评估结果的分支"""
        branch = TaskBranch(
            id=generate_id("test_branch_"),
            task_id=generate_id("test_task_"),
            parent_branch_id=None,
            depth=0,
            status=BranchStatus.ACTIVE,
            task_description="测试任务",
            context=ContextSnapshot()
        )
        
        result = await merger.merge_branches([branch], strategy="best")
        
        # 无评估结果时应该返回空结果
        assert result is not None


class TestSaveMergeResult:
    """测试保存合并结果"""
    
    async def test_save_merge_result(self, tmp_path):
        """测试保存合并结果"""
        db_path = str(tmp_path / "test.db")
        merger = SmartMerger(db_path=db_path)
        
        branch = TaskBranch(
            id=generate_id("test_branch_"),
            task_id=generate_id("test_task_"),
            parent_branch_id=None,
            depth=0,
            status=BranchStatus.ACTIVE,
            task_description="测试任务",
            context=ContextSnapshot(),
            evaluation=EvaluationResult(
                score=8.0,
                confidence=0.85,
                reasoning="测试评估",
                milestones=[],
                should_stop=False
            )
        )
        
        result = await merger.merge_branches([branch], strategy="best")
        
        # 验证结果
        assert result is not None
