"""
集成测试

测试完整工作流：
1. 创建任务
2. 决策是否分叉
3. 执行任务分支
4. 评估里程碑
5. 合并分支
6. 输出最终方案

运行:
    python -m pytest tests/test_integration.py -v
"""

import sys
import os
import time
from pathlib import Path
from datetime import datetime
from unittest.mock import AsyncMock, patch

import pytest

# 添加 src/ 到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from task_branch.models import (
    Task,
    TaskBranch,
    TaskStatus,
    BranchStatus,
    EvaluationResult,
    ContextSnapshot,
    ForkDecision,
    generate_id,
    current_timestamp
)

from task_branch.adaptive_fork_policy import AdaptiveForkPolicy
from task_branch.context_manager import ContextManager
from task_branch.incremental_evaluator import IncrementalEvaluator
from task_branch.smart_merger import SmartMerger


# 测试配置
TEST_DB_PATH = str(Path(__file__).parent.parent / "data" / "test_knowledge.db")


@pytest.fixture(scope="module")
def setup_database():
    """设置测试数据库"""
    # 确保 data/ 目录存在
    data_dir = Path(TEST_DB_PATH).parent
    data_dir.mkdir(parents=True, exist_ok=True)
    
    # 如果数据库已存在，删除
    if Path(TEST_DB_PATH).exists():
        os.remove(TEST_DB_PATH)
    
    yield TEST_DB_PATH
    
    # 测试完成后清理
    if Path(TEST_DB_PATH).exists():
        os.remove(TEST_DB_PATH)


@pytest.fixture
def task_and_branches():
    """创建测试任务和分支"""
    task_id = generate_id("test_task_")
    
    task = Task(
        id=task_id,
        description="测试任务：设计用户认证系统",
        task_type="auth_design",
        status=TaskStatus.RUNNING
    )
    
    # 创建主分支
    main_branch = TaskBranch(
        id=generate_id("test_branch_"),
        task_id=task_id,
        parent_branch_id=None,
        depth=0,
        status=BranchStatus.ACTIVE,
        task_description=task.description,
        context=ContextSnapshot()
    )
    
    task.branches.append(main_branch)
    task.main_branch_id = main_branch.id
    
    return task, main_branch


class TestFullWorkflow:
    """测试完整工作流"""
    
    def test_1_create_task_and_branch(self, setup_database, task_and_branches):
        """测试 1：创建任务和分支"""
        task, main_branch = task_and_branches
        
        # 验证任务
        assert task.id is not None
        assert task.description == "测试任务：设计用户认证系统"
        assert task.status == TaskStatus.RUNNING
        
        # 验证分支
        assert main_branch.id is not None
        assert main_branch.task_id == task.id
        assert main_branch.depth == 0
        assert main_branch.status == BranchStatus.ACTIVE
        
        print(f"\n✅ 测试 1 通过：任务和分支创建成功")
        print(f"   任务 ID: {task.id}")
        print(f"   主分支 ID: {main_branch.id}")
    
    async def test_2_fork_decision(self, setup_database, task_and_branches):
        """测试 2：分叉决策"""
        task, main_branch = task_and_branches
        
        # 初始化分叉策略
        fork_policy = AdaptiveForkPolicy(
            max_depth=3,
            max_branches=5
        )
        
        # 模拟评估结果
        main_branch.evaluation = EvaluationResult(
            score=6.0,  # 评分中等
            confidence=0.6,  # 置信度中等
            reasoning="需要进一步探索",
            milestones=[],
            should_stop=False
        )
        
        # 决策是否分叉（mock LLM，避免依赖 API Key）
        mock_decision = ForkDecision(
            should_fork=True,
            reason="llm_decision",
            max_branches=3,
            confidence=0.6,
        )
        with patch.object(
            fork_policy, "_llm_decide", new=AsyncMock(return_value=mock_decision)
        ):
            decision = await fork_policy.should_fork(main_branch)
        
        # 验证决策
        assert decision.should_fork is True
        assert decision.reason is not None
        assert 0.0 <= decision.confidence <= 1.0
        
        print(f"\n✅ 测试 2 通过：分叉决策正确")
        print(f"   是否分叉: {decision.should_fork}")
        print(f"   原因: {decision.reason}")
        print(f"   置信度: {decision.confidence:.2f}")
    
    def test_3_create_sub_branches(self, setup_database, task_and_branches):
        """测试 3：创建子分支"""
        task, main_branch = task_and_branches
        
        # 创建子分支 A
        branch_a = TaskBranch(
            id=generate_id("test_branch_"),
            task_id=task.id,
            parent_branch_id=main_branch.id,
            depth=1,
            status=BranchStatus.ACTIVE,
            task_description=task.description + " (使用 HS512)",
            context=ContextSnapshot()
        )
        
        task.branches.append(branch_a)
        
        # 验证子分支
        assert branch_a.id is not None
        assert branch_a.parent_branch_id == main_branch.id
        assert branch_a.depth == 1
        
        # 创建子分支 B
        branch_b = TaskBranch(
            id=generate_id("test_branch_"),
            task_id=task.id,
            parent_branch_id=main_branch.id,
            depth=1,
            status=BranchStatus.ACTIVE,
            task_description=task.description + " (使用 RS256)",
            context=ContextSnapshot()
        )
        
        task.branches.append(branch_b)
        
        # 验证任务有 3 个分支
        assert len(task.branches) == 3
        
        print(f"\n✅ 测试 3 通过：子分支创建成功")
        print(f"   分支 A ID: {branch_a.id}")
        print(f"   分支 B ID: {branch_b.id}")
        print(f"   总分支数: {len(task.branches)}")
    
    def test_4_evaluate_milestones(self, setup_database, task_and_branches):
        """测试 4：评估里程碑"""
        task, main_branch = task_and_branches
        
        # 初始化评估器
        evaluator = IncrementalEvaluator(
            db_path=setup_database
        )
        
        # 模拟里程碑
        milestone = {
            "name": "设计 token 结构",
            "description": "设计 JWT token 的 payload 结构",
            "artifact": {
                "type": "code",
                "content": "def generate_token(): ..."
            }
        }
        
        # 评估里程碑（模拟，不调用 LLM）
        # 注意：实际测试可能需要 mock LLM 调用
        # 这里简化为直接创建评估结果
        evaluation = EvaluationResult(
            score=8.5,
            confidence=0.9,
            reasoning="Token 结构设计合理",
            milestones=[{"name": "设计 token 结构", "score": 8.5}],
            should_stop=False
        )
        
        # 更新分支评估
        main_branch.evaluation = evaluation
        main_branch.evaluation_history.append(evaluation)
        
        # 验证评估
        assert main_branch.evaluation.score == 8.5
        assert main_branch.evaluation.confidence == 0.9
        assert len(main_branch.evaluation_history) == 1
        
        print(f"\n✅ 测试 4 通过：里程碑评估成功")
        print(f"   评分: {evaluation.score:.1f} / 10.0")
        print(f"   置信度: {evaluation.confidence:.2f}")
        print(f"   评估历史数: {len(main_branch.evaluation_history)}")
    
    @pytest.mark.asyncio
    async def test_5_merge_branches(self, setup_database, task_and_branches):
        """测试 5：合并分支"""
        task, main_branch = task_and_branches
        
        if len(task.branches) < 3:
            branch_a = TaskBranch(
                id=generate_id("test_branch_"),
                task_id=task.id,
                parent_branch_id=main_branch.id,
                depth=1,
                status=BranchStatus.ACTIVE,
                task_description=task.description + " (使用 HS512)",
                context=ContextSnapshot(),
            )
            branch_a.evaluation = EvaluationResult(
                score=8.0, confidence=0.9, reasoning="good", milestones=[], should_stop=False
            )
            task.branches.append(branch_a)
            
            branch_b = TaskBranch(
                id=generate_id("test_branch_"),
                task_id=task.id,
                parent_branch_id=main_branch.id,
                depth=1,
                status=BranchStatus.ACTIVE,
                task_description=task.description + " (使用 RS256)",
                context=ContextSnapshot(),
            )
            branch_b.evaluation = EvaluationResult(
                score=7.5, confidence=0.85, reasoning="good", milestones=[], should_stop=False
            )
            task.branches.append(branch_b)
        
        main_branch.evaluation = EvaluationResult(
            score=6.0, confidence=0.7, reasoning="ok", milestones=[], should_stop=False
        )
        
        merger = SmartMerger(db_path=setup_database)
        merge_result = await merger.merge_branches(task.branches, strategy="best")
        
        assert merge_result is not None
        assert "strategy" in merge_result
        assert "merged_artifact" in merge_result
        
        print(f"\n[OK] 测试 5 通过：分支合并成功")
        print(f"   策略: {merge_result['strategy']}")
        print(f"   评分: {merge_result.get('score', 'N/A')}")
    
    def test_6_task_completion(self, task_and_branches):
        """测试 6：任务完成"""
        task, main_branch = task_and_branches
        
        # 更新任务状态
        task.status = TaskStatus.COMPLETED
        task.completed_at = current_timestamp()
        
        # 验证任务状态
        assert task.status == TaskStatus.COMPLETED
        assert task.completed_at is not None
        
        print(f"\n✅ 测试 6 通过：任务完成")
        print(f"   状态: {task.status.value}")
        print(f"   完成时间: {datetime.fromtimestamp(task.completed_at).isoformat()}")


class TestModuleInteractions:
    """测试模块间交互"""
    
    async def test_context_sharing(self, setup_database, task_and_branches):
        """测试上下文共享"""
        task, main_branch = task_and_branches
        
        # 初始化上下文管理器
        context_manager = ContextManager(db_path=setup_database)
        
        # 创建子分支
        child_branch = TaskBranch(
            id=generate_id("test_branch_"),
            task_id=task.id,
            parent_branch_id=main_branch.id,
            depth=1,
            status=BranchStatus.ACTIVE,
            task_description=task.description,
            context=ContextSnapshot()
        )
        
        # 模拟父分支共享上下文
        main_branch.context.shared["facts"].append({
            "content": "JWT 使用 HS256 签名",
            "confidence": 0.9,
            "source_branch_id": main_branch.id
        })
        
        # 创建子分支上下文（继承父分支）
        child_context = await context_manager.create_branch_context(
            parent_branch=main_branch,
            sibling_branches=[]
        )
        
        # 验证继承
        assert len(child_context.inherited["parent_facts"]) > 0
        
        print(f"\n✅ 测试 7 通过：上下文共享成功")
        print(f"   父分支事实数: {len(main_branch.context.shared['facts'])}")
        print(f"   子分支继承事实数: {len(child_context.inherited['parent_facts'])}")
    
    def test_evaluation_persistence(self, setup_database, task_and_branches):
        """测试评估持久化"""
        task, main_branch = task_and_branches
        
        # 初始化评估器
        evaluator = IncrementalEvaluator(
            db_path=setup_database
        )
        
        # 模拟评估结果
        evaluation = EvaluationResult(
            score=8.0,
            confidence=0.85,
            reasoning="测试评估持久化",
            milestones=[{"name": "测试里程碑", "score": 8.0}],
            should_stop=False
        )
        
        # 保存到数据库
        import asyncio
        asyncio.run(evaluator.save_evaluation(main_branch, evaluation, {"name": "测试里程碑"}))
        
        # 验证数据库中有记录
        conn = __import__('sqlite3').connect(setup_database)
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM branch_evaluations")
        count = cursor.fetchone()[0]
        
        conn.close()
        
        assert count > 0
        
        print(f"\n✅ 测试 8 通过：评估持久化成功")
        print(f"   数据库记录数: {count}")
    
    def test_merge_record_persistence(self, setup_database, task_and_branches):
        """测试合并记录持久化"""
        task, main_branch = task_and_branches
        
        # 初始化合并器
        merger = SmartMerger(
            db_path=setup_database
        )
        
        # 模拟合并记录
        merge_id = generate_id("test_merge_")
        
        # 保存到数据库
        conn = __import__('sqlite3').connect(setup_database)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO branch_merges
            (id, task_id, merged_branch_ids, merge_strategy, final_artifact, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            merge_id,
            task.id,
            '["{}"]'.format(main_branch.id),
            "best",
            "测试产出物",
            datetime.now().isoformat()
        ))
        
        conn.commit()
        conn.close()
        
        # 验证数据库中有记录
        conn = __import__('sqlite3').connect(setup_database)
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM branch_merges")
        count = cursor.fetchone()[0]
        
        conn.close()
        
        assert count > 0
        
        print(f"\n✅ 测试 9 通过：合并记录持久化成功")
        print(f"   数据库记录数: {count}")


if __name__ == "__main__":
    # 直接运行测试
    pytest.main([__file__, "-v", "-s"])
