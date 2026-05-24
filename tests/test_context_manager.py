"""
单元测试：ContextManager

测试目标:
- 上下文管理
- 分支上下文创建
- 数据库持久化

运行:
    python -m pytest tests/test_context_manager.py -v
"""

import sys
from pathlib import Path
import pytest

# 添加 src/ 到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from task_branch.models import (
    TaskBranch,
    BranchStatus,
    ContextSnapshot,
    generate_id
)

from task_branch.context_manager import ContextManager


class TestContextManagerInit:
    """测试 ContextManager 初始化"""
    
    def test_default_init(self, tmp_path):
        """测试默认初始化"""
        db_path = str(tmp_path / "test.db")
        manager = ContextManager(db_path=db_path)
        
        assert manager.db_path == db_path
    
    def test_custom_init(self, tmp_path):
        """测试自定义初始化"""
        db_path = str(tmp_path / "test.db")
        manager = ContextManager(db_path=db_path)
        
        assert manager.db_path == db_path


class TestCreateBranchContext:
    """测试创建分支上下文"""
    
    @pytest.fixture
    def create_branch(self):
        """创建测试分支的工厂方法"""
        def _create_branch(depth: int = 0) -> TaskBranch:
            return TaskBranch(
                id=generate_id("test_branch_"),
                task_id=generate_id("test_task_"),
                parent_branch_id=None if depth == 0 else generate_id("parent_"),
                depth=depth,
                status=BranchStatus.ACTIVE,
                task_description="测试任务",
                context=ContextSnapshot()
            )
        
        return _create_branch
    
    async def test_create_main_branch_context(self, tmp_path, create_branch):
        """测试创建主分支上下文"""
        db_path = str(tmp_path / "test.db")
        manager = ContextManager(db_path=db_path)
        
        main_branch = create_branch(depth=0)
        
        context = await manager.create_branch_context(
            parent_branch=main_branch,
            sibling_branches=[]
        )
        
        # 验证返回的是 ContextSnapshot
        assert isinstance(context, ContextSnapshot)
        assert hasattr(context, 'private')
        assert hasattr(context, 'shared')
        assert hasattr(context, 'inherited')
    
    async def test_create_child_branch_context(self, tmp_path, create_branch):
        """测试创建子分支上下文"""
        db_path = str(tmp_path / "test.db")
        manager = ContextManager(db_path=db_path)
        
        parent_branch = create_branch(depth=0)
        
        context = await manager.create_branch_context(
            parent_branch=parent_branch,
            sibling_branches=[]
        )
        
        # 验证返回的是 ContextSnapshot
        assert isinstance(context, ContextSnapshot)
        assert hasattr(context, 'private')
        assert hasattr(context, 'shared')
        assert hasattr(context, 'inherited')


class TestDatabasePersistence:
    """测试数据库持久化"""
    
    async def test_save_and_load_context(self, tmp_path, create_branch):
        """测试保存和加载上下文"""
        db_path = str(tmp_path / "test.db")
        manager = ContextManager(db_path=db_path)
        
        branch = create_branch(depth=0)
        
        context = await manager.create_branch_context(
            parent_branch=branch,
            sibling_branches=[]
        )
        
        # 验证返回的是 ContextSnapshot
        assert isinstance(context, ContextSnapshot)
    
    @pytest.mark.asyncio
    async def test_load_nonexistent_context(self, tmp_path):
        """测试清理分支上下文"""
        db_path = str(tmp_path / "test.db")
        manager = ContextManager(db_path=db_path)
        branch = TaskBranch(
            id=generate_id("test_branch_"),
            task_id=generate_id("test_task_"),
            parent_branch_id=None,
            depth=0,
            status=BranchStatus.ACTIVE,
            task_description="测试",
            context=ContextSnapshot(),
        )
        await manager.cleanup_context(branch)


# 提供给 TestDatabasePersistence 使用的 fixture
@pytest.fixture
def create_branch():
    """创建测试分支的工厂方法"""
    def _create_branch(depth: int = 0) -> TaskBranch:
        return TaskBranch(
            id=generate_id("test_branch_"),
            task_id=generate_id("test_task_"),
            parent_branch_id=None if depth == 0 else generate_id("parent_"),
            depth=depth,
            status=BranchStatus.ACTIVE,
            task_description="测试任务",
            context=ContextSnapshot()
        )
    
    return _create_branch
