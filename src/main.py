"""
Task Branch Optimization v2.0 - 主入口

功能:
- CLI 接口 (命令行)
- 初始化数据库
- 运行示例任务

依赖: argparse (内置), sqlite3 (内置), litellm
"""

import argparse
import sqlite3
import asyncio
import sys
from pathlib import Path
from datetime import datetime


# 导入核心模块
from task_branch.models import (
    Task,
    TaskBranch,
    TaskStatus,
    BranchStatus,
    EvaluationResult,
    ContextSnapshot,
    Budget
)

from task_branch.adaptive_fork_policy import AdaptiveForkPolicy
from task_branch.context_manager import ContextManager
from task_branch.incremental_evaluator import IncrementalEvaluator
from task_branch.smart_merger import SmartMerger
from task_branch.llm_config import get_default_model


def init_database(db_path: str):
    """
    初始化数据库 (创建所有表)
    
    Args:
        db_path: SQLite 数据库路径
    """
    print(f"[INIT] 初始化数据库: {db_path}")
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 创建 branch_knowledge 表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS branch_knowledge (
            id TEXT PRIMARY KEY,
            knowledge_type TEXT NOT NULL,
            content TEXT NOT NULL,
            confidence REAL NOT NULL,
            source_task_id TEXT,
            source_branch_id TEXT,
            tags TEXT,
            embedding TEXT,
            used_count INTEGER DEFAULT 0,
            last_used_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # 创建 branch_evaluations 表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS branch_evaluations (
            id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL,
            branch_id TEXT NOT NULL,
            score REAL NOT NULL,
            confidence REAL NOT NULL,
            reasoning TEXT,
            milestones TEXT,
            execution_time INTEGER,
            cost REAL,
            tokens INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # 创建 branch_merges 表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS branch_merges (
            id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL,
            merged_branch_ids TEXT NOT NULL,
            merge_strategy TEXT NOT NULL,
            final_artifact TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # 创建 task_type_analytics 表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS task_type_analytics (
            task_type TEXT PRIMARY KEY,
            avg_score REAL,
            best_score REAL,
            worst_score REAL,
            success_rate REAL,
            avg_cost REAL,
            common_failures TEXT,
            sample_size INTEGER,
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # 创建索引
    try:
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_type ON branch_knowledge(knowledge_type)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_created ON branch_knowledge(created_at DESC)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_tags ON branch_knowledge(tags)")
        
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_evaluations_task ON branch_evaluations(task_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_evaluations_score ON branch_evaluations(score DESC)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_evaluations_created ON branch_evaluations(created_at DESC)")
    except:
        pass  # 索引可能已存在
    
    conn.commit()
    conn.close()
    
    print("[OK] 数据库初始化完成")


async def run_demo_task(db_path: str):
    """运行示例任务（异步）"""
    print("[DEMO] 开始运行示例任务: 设计用户认证系统")
    print()
    
    # 1. 创建任务
    task_id = f"task_{datetime.now().strftime('%Y%m%d%H%M%S')}"
    
    task = Task(
        id=task_id,
        description="设计用户认证系统 (JWT + Redis)",
        task_type="auth_design",
        status=TaskStatus.RUNNING
    )
    
    print(f"[OK] 创建任务: {task_id}")
    print(f"   描述: {task.description}")
    print()
    
    # 2. 创建主分支
    main_branch = TaskBranch(
        id=f"{task_id}_main",
        task_id=task_id,
        parent_branch_id=None,
        depth=0,
        status=BranchStatus.ACTIVE,
        task_description=task.description,
        context=ContextSnapshot()
    )
    
    task.branches.append(main_branch)
    task.main_branch_id = main_branch.id
    
    print(f"[OK] 创建主分支: {main_branch.id}")
    print()
    
    # 3. 初始化核心模块
    default_model = get_default_model()

    fork_policy = AdaptiveForkPolicy(
        max_depth=3,
        max_branches=5,
        llm_model=default_model,
    )
    
    context_manager = ContextManager(db_path=db_path)
    
    evaluator = IncrementalEvaluator(
        db_path=db_path,
        llm_model=default_model,
    )
    
    merger = SmartMerger(
        db_path=db_path,
        llm_model=default_model,
    )
    
    print("[OK] 核心模块初始化完成")
    print()
    print("[RUN] 模拟执行任务...")
    print()
    
    # 模拟步骤 1: 设计 token 结构
    print("步骤 1/3: 设计 token 结构")
    
    milestone_1 = {
        "name": "设计 token 结构",
        "description": "设计 JWT token 的 payload 结构",
        "artifact": {
            "type": "code",
            "content": """
import jwt
from datetime import datetime, timedelta

def generate_token(user_id: str, secret: str) -> str:
    payload = {
        "sub": user_id,
        "iat": datetime.utcnow(),
        "exp": datetime.utcnow() + timedelta(hours=24)
    }
    return jwt.encode(payload, secret, algorithm="HS256")
"""
        }
    }
    
    # 评估里程碑
    eval_1 = await evaluator.evaluate_milestone(main_branch, milestone_1)
    
    print(f"   评分: {eval_1.score:.1f} / 10.0")
    print(f"   置信度: {eval_1.confidence:.2f}")
    print(f"   早停: {'是' if eval_1.should_stop else '否'}")
    print()
    
    # 模拟步骤 2: 实现生成逻辑
    print("步骤 2/3: 实现生成逻辑")
    
    milestone_2 = {
        "name": "实现生成逻辑",
        "description": "实现 token 生成和验证逻辑",
        "artifact": {
            "type": "code",
            "content": """
def verify_token(token: str, secret: str) -> dict:
    try:
        payload = jwt.decode(token, secret, algorithms=["HS256"])
        return {"valid": True, "user_id": payload["sub"]}
    except jwt.ExpiredSignatureError:
        return {"valid": False, "error": "Token expired"}
    except jwt.InvalidTokenError:
        return {"valid": False, "error": "Invalid token"}
"""
        }
    }
    
    # 评估里程碑
    eval_2 = await evaluator.evaluate_milestone(main_branch, milestone_2)
    
    print(f"   评分: {eval_2.score:.1f} / 10.0")
    print(f"   置信度: {eval_2.confidence:.2f}")
    print(f"   早停: {'是' if eval_2.should_stop else '否'}")
    print()
    
    # 模拟步骤 3: 决策是否分叉
    print("步骤 3/3: 决策是否分叉")
    
    fork_decision = await fork_policy.should_fork(main_branch)
    
    print(f"   是否分叉: {'是' if fork_decision.should_fork else '否'}")
    print(f"   原因: {fork_decision.reason}")
    print(f"   置信度: {fork_decision.confidence:.2f}")
    print()
    
    # 5. 模拟分叉 (如果决策为是)
    if fork_decision.should_fork:
        print("[FORK] 模拟分叉...")
        print()
        
        branch_a = TaskBranch(
            id=f"{task_id}_branch_a",
            task_id=task_id,
            parent_branch_id=main_branch.id,
            depth=1,
            status=BranchStatus.ACTIVE,
            task_description=task.description + " (使用 HS512)",
            context=context_manager.create_branch_context(main_branch, []),
        )
        task.branches.append(branch_a)
        print(f"[OK] 创建分支 A: {branch_a.id}")
        print()
        
        branch_b = TaskBranch(
            id=f"{task_id}_branch_b",
            task_id=task_id,
            parent_branch_id=main_branch.id,
            depth=1,
            status=BranchStatus.ACTIVE,
            task_description=task.description + " (使用 RS256)",
            context=context_manager.create_branch_context(main_branch, [branch_a]),
        )
        task.branches.append(branch_b)
        print(f"[OK] 创建分支 B: {branch_b.id}")
        print()
    
    print("[MERGE] 模拟合并...")
    print()
    
    merge_result = {"strategy": "none", "score": 0.0, "explanation": ""}
    if len(task.branches) > 1:
        merge_result = await merger.merge_branches(task.branches, strategy="best")
        print("[OK] 合并完成")
        print(f"   策略: {merge_result['strategy']}")
        print(f"   评分: {merge_result['score']:.1f} / 10.0")
        print(f"   说明: {merge_result['explanation']}")
        print()
        task.final_artifact = merge_result["merged_artifact"]
        task.merged_branch_ids = [b.id for b in task.branches]
    else:
        task.final_artifact = main_branch.artifacts[-1] if main_branch.artifacts else None
        task.merged_branch_ids = [main_branch.id]
        print("[OK] 只有一个分支，无需合并")
        print()
    
    # 7. 完成任务
    task.status = TaskStatus.COMPLETED
    task.completed_at = datetime.now().timestamp()
    
    print("[DONE] 任务完成！")
    print()
    print("=" * 60)
    print("任务总结")
    print("=" * 60)
    print(f"任务 ID: {task.id}")
    print(f"描述: {task.description}")
    print(f"状态: {task.status.value}")
    print(f"分支数: {len(task.branches)}")
    print(f"合并策略: {merge_result['strategy']}")
    if len(task.branches) > 1:
        print(f"最终评分: {merge_result['score']:.1f} / 10.0")
    else:
        print("最终评分: N/A")
    print("=" * 60)
    print()
    print("[SAVE] 保存到数据库...")
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 保存任务 (简化，只保存 ID 和状态)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY,
            description TEXT,
            task_type TEXT,
            status TEXT,
            main_branch_id TEXT,
            created_at TIMESTAMP,
            completed_at TIMESTAMP
        )
    """)
    
    cursor.execute("""
        INSERT OR REPLACE INTO tasks
        (id, description, task_type, status, main_branch_id, created_at, completed_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        task.id,
        task.description,
        task.task_type,
        task.status.value,
        task.main_branch_id,
        datetime.fromtimestamp(task.created_at).isoformat(),
        datetime.fromtimestamp(task.completed_at).isoformat() if task.completed_at else None
    ))
    
    conn.commit()
    conn.close()
    
    print("[OK] 保存完成")
    print()
    print("[DONE] 示例任务运行完成！")


def main():
    """主函数"""
    project_root = Path(__file__).resolve().parent.parent
    default_db = project_root / "data" / "task_branch.db"

    parser = argparse.ArgumentParser(description="Task Branch Optimization v2.0")
    parser.add_argument("command", choices=["init", "demo", "help"], help="命令")
    parser.add_argument("--db", default=str(default_db), help="数据库路径")

    args = parser.parse_args()

    if args.command == "init":
        Path(args.db).parent.mkdir(parents=True, exist_ok=True)
        init_database(args.db)
    elif args.command == "demo":
        Path(args.db).parent.mkdir(parents=True, exist_ok=True)
        init_database(args.db)
        asyncio.run(run_demo_task(args.db))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
