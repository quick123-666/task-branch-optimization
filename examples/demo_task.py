"""
示例任务：用户认证系统设计

演示 Task Branch 完整工作流：
1. 创建任务
2. 决策是否分叉
3. 执行任务分支
4. 评估里程碑
5. 合并分支
6. 输出最终方案

运行:
    python examples/demo_task.py --db data/knowledge.db
"""

import sys
import os
import time
from pathlib import Path

# 添加 src/ 到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from task_branch.models import (
    Task,
    TaskBranch,
    TaskStatus,
    BranchStatus,
    EvaluationResult,
    ContextSnapshot,
    generate_id
)

from task_branch.adaptive_fork_policy import AdaptiveForkPolicy
from task_branch.context_manager import ContextManager
from task_branch.incremental_evaluator import IncrementalEvaluator
from task_branch.smart_merger import SmartMerger


def design_auth_system(task_description: str, db_path: str):
    """
    设计用户认证系统
    
    Args:
        task_description: 任务描述
        db_path: 数据库路径
    """
    print("="*60)
    print("🚀 开始任务: 设计用户认证系统")
    print("="*60)
    print()
    
    # 1. 创建任务
    task_id = generate_id("task_")
    
    task = Task(
        id=task_id,
        description=task_description,
        task_type="auth_design",
        status=TaskStatus.RUNNING
    )
    
    print(f"✅ 创建任务: {task_id}")
    print(f"   描述: {task_description}")
    print()
    
    # 2. 初始化核心模块
    print("="*60)
    print("📦 初始化核心模块")
    print("="*60)
    print()
    
    fork_policy = AdaptiveForkPolicy(
        max_depth=3,
        max_branches=5,
        llm_model="anthropic/claude-sonnet-4-20250514"
    )
    
    context_manager = ContextManager(db_path=db_path)
    
    evaluator = IncrementalEvaluator(
        db_path=db_path,
        llm_model="anthropic/claude-sonnet-4-20250514"
    )
    
    merger = SmartMerger(
        db_path=db_path,
        llm_model="anthropic/claude-sonnet-4-20250514"
    )
    
    print("✅ 初始化完成")
    print()
    
    # 3. 创建主分支
    print("="*60)
    print("🌿 创建主分支")
    print("="*60)
    print()
    
    main_branch = TaskBranch(
        id=generate_id("branch_"),
        task_id=task_id,
        parent_branch_id=None,
        depth=0,
        status=BranchStatus.ACTIVE,
        task_description=task_description,
        context=ContextSnapshot()
    )
    
    task.branches.append(main_branch)
    task.main_branch_id = main_branch.id
    
    print(f"✅ 创建主分支: {main_branch.id}")
    print()
    
    # 4. 执行任务（模拟）
    print("="*60)
    print("🔨 执行任务")
    print("="*60)
    print()
    
    # 模拟步骤 1: 设计 token 结构
    print("📋 步骤 1/3: 设计 token 结构")
    print("-" * 60)
    
    milestone_1 = {
        "name": "设计 token 结构",
        "description": "设计 JWT token 的 payload 结构",
        "artifact": {
            "type": "code",
            "content": """
import jwt
from datetime import datetime, timedelta

def generate_token(user_id: str, secret: str) -> str:
    \"\"\"生成 JWT token\"\"\"
    payload = {
        "sub": user_id,
        "iat": datetime.utcnow(),
        "exp": datetime.utcnow() + timedelta(hours=24),
        "roles": ["user"]
    }
    return jwt.encode(payload, secret, algorithm="HS256")
"""
        }
    }
    
    # 评估里程碑
    eval_1 = evaluator.evaluate_milestone(main_branch, milestone_1)
    main_branch.evaluation_history.append(eval_1)
    main_branch.artifacts.append(milestone_1["artifact"])
    
    print(f"   评分: {eval_1.score:.1f} / 10.0")
    print(f"   置信度: {eval_1.confidence:.2f}")
    print(f"   早停: {'是' if eval_1.should_stop else '否'}")
    print()
    
    # 模拟步骤 2: 实现生成逻辑
    print("📋 步骤 2/3: 实现生成逻辑")
    print("-" * 60)
    
    milestone_2 = {
        "name": "实现生成逻辑",
        "description": "实现 token 生成和验证逻辑",
        "artifact": {
            "type": "code",
            "content": """
def verify_token(token: str, secret: str) -> dict:
    \"\"\"验证 JWT token\"\"\"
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
    eval_2 = evaluator.evaluate_milestone(main_branch, milestone_2)
    main_branch.evaluation_history.append(eval_2)
    main_branch.artifacts.append(milestone_2["artifact"])
    
    print(f"   评分: {eval_2.score:.1f} / 10.0")
    print(f"   置信度: {eval_2.confidence:.2f}")
    print(f"   早停: {'是' if eval_2.should_stop else '否'}")
    print()
    
    # 5. 决策是否分叉
    print("="*60)
    print("🤔 决策是否分叉")
    print("="*60)
    print()
    
    fork_decision = fork_policy.should_fork(main_branch)
    
    print(f"   是否分叉: {'是' if fork_decision.should_fork else '否'}")
    print(f"   原因: {fork_decision.reason}")
    print(f"   置信度: {fork_decision.confidence:.2f}")
    print()
    
    # 6. 模拟分叉（如果决策为是）
    branches_to_merge = [main_branch]
    
    if fork_decision.should_fork:
        print("="*60)
        print("🌿 创建分支")
        print("="*60)
        print()
        
        # 分支 A: HS512
        print("📋 分支 A: 使用 HS512 签名")
        print("-" * 60)
        
        branch_a = TaskBranch(
            id=generate_id("branch_"),
            task_id=task_id,
            parent_branch_id=main_branch.id,
            depth=1,
            status=BranchStatus.ACTIVE,
            task_description=task_description + " (使用 HS512)",
            context=context_manager.create_branch_context(main_branch, [])
        )
        
        # 模拟分支 A 执行
        branch_a.artifacts.append({
            "type": "code",
            "content": """
# 使用 HS512 签名 (性能更好)
def generate_token(user_id: str, secret: str) -> str:
    payload = {...}
    return jwt.encode(payload, secret, algorithm="HS512")
"""
        })
        
        # 评估分支 A
        eval_a = EvaluationResult(
            score=8.5,
            confidence=0.9,
            reasoning="HS512 性能比 RS256 好 3x",
            milestones=[{"name": "HS512 实现", "score": 8.5}],
            should_stop=False
        )
        
        branch_a.evaluation = eval_a
        branch_a.evaluation_history.append(eval_a)
        
        task.branches.append(branch_a)
        branches_to_merge.append(branch_a)
        
        print(f"✅ 创建分支 A: {branch_a.id}")
        print(f"   评分: {eval_a.score:.1f} / 10.0")
        print()
        
        # 分支 B: RS256
        print("📋 分支 B: 使用 RS256 签名")
        print("-" * 60)
        
        branch_b = TaskBranch(
            id=generate_id("branch_"),
            task_id=task_id,
            parent_branch_id=main_branch.id,
            depth=1,
            status=BranchStatus.ACTIVE,
            task_description=task_description + " (使用 RS256)",
            context=context_manager.create_branch_context(main_branch, [branch_a])
        )
        
        # 模拟分支 B 执行
        branch_b.artifacts.append({
            "type": "code",
            "content": """
# 使用 RS256 签名 (更安全，但性能差)
def generate_token(user_id: str, private_key: str) -> str:
    payload = {...}
    return jwt.encode(payload, private_key, algorithm="RS256")
"""
        })
        
        # 评估分支 B
        eval_b = EvaluationResult(
            score=7.2,
            confidence=0.8,
            reasoning="RS256 更安全，但性能比 HS512 差 3x",
            milestones=[{"name": "RS256 实现", "score": 7.2}],
            should_stop=False
        )
        
        branch_b.evaluation = eval_b
        branch_b.evaluation_history.append(eval_b)
        
        task.branches.append(branch_b)
        branches_to_merge.append(branch_b)
        
        print(f"✅ 创建分支 B: {branch_b.id}")
        print(f"   评分: {eval_b.score:.1f} / 10.0")
        print()
    
    # 7. 合并分支
    print("="*60)
    print("🔀 合并分支")
    print("="*60)
    print()
    
    if len(branches_to_merge) > 1:
        # 使用 "partial" 策略
        print("📋 策略: partial (提取优秀部分)")
        print("-" * 60)
        
        merge_result = merger.merge_branches(
            branches_to_merge,
            strategy="partial"
        )
        
        print(f"✅ 合并完成")
        print(f"   策略: {merge_result['strategy']}")
        print(f"   评分: {merge_result['score']:.1f} / 10.0")
        print(f"   说明: {merge_result['explanation'][:100]}...")
        print()
        
        # 更新任务
        task.final_artifact = merge_result["merged_artifact"]
        task.merged_branch_ids = [b.id for b in branches_to_merge]
    else:
        # 只有一个分支，直接返回
        task.final_artifact = main_branch.artifacts[-1] if main_branch.artifacts else None
        task.merged_branch_ids = [main_branch.id]
        
        print("✅ 只有一个分支，无需合并")
        print()
    
    # 8. 完成任务
    task.status = TaskStatus.COMPLETED
    task.completed_at = time.time()
    
    # 9. 输出最终方案
    print("="*60)
    print("🎉 任务完成！")
    print("="*60)
    print()
    
    print("📊 任务总结")
    print("-" * 60)
    print(f"任务 ID: {task.id}")
    print(f"描述: {task.description}")
    print(f"状态: {task.status.value}")
    print(f"分支数: {len(task.branches)}")
    print(f"合并策略: {merge_result['strategy'] if len(task.branches) > 1 else 'none'}")
    print(f"最终评分: {merge_result['score']:.1f} / 10.0" if len(task.branches) > 1 else "N/A")
    print()
    
    print("📦 最终产出物")
    print("-" * 60)
    print(task.final_artifact if task.final_artifact else "无")
    print()
    
    print("="*60)
    print("🎉 示例任务运行完成！")
    print("="*60)


def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description="示例任务：设计用户认证系统")
    parser.add_argument("--db", default=str(Path.home() / "Desktop/kuakegongxxiang/Task Branch Optimization v2.0/data/knowledge.db"), help="数据库路径")
    parser.add_argument("--task", default="设计用户认证系统 (JWT + Redis)", help="任务描述")
    
    args = parser.parse_args()
    
    # 确保 data/ 目录存在
    data_dir = Path(args.db).parent
    data_dir.mkdir(parents=True, exist_ok=True)
    
    # 运行示例任务
    design_auth_system(args.task, args.db)


if __name__ == "__main__":
    main()
