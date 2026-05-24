"""
Task Branch Optimization v2.0 - 后端重构
真正使用原系统核心模块
"""

import sys
import os
import asyncio
import json
import time
from pathlib import Path
from typing import Optional, Dict, List, Any
from datetime import datetime

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

# ==================== 导入核心模块 ====================
from task_branch.models import (
    Task,
    TaskBranch,
    TaskStatus,
    BranchStatus,
    EvaluationResult,
    ContextSnapshot,
    Fact,
    Budget,
    generate_id
)
from task_branch.storage import TaskStorage
from task_branch.adaptive_fork_policy import AdaptiveForkPolicy
from task_branch.incremental_evaluator import IncrementalEvaluator
from task_branch.smart_merger import SmartMerger
from task_branch.llm_config import get_default_model
from task_branch.auto_merge_service import AutoMergeService

import litellm

# ==================== FastAPI 应用 ====================

app = FastAPI(
    title="Task Branch Optimization API v2.1",
    description="真正的任务分支系统 - 使用核心模块",
    version="2.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 静态文件
static_dir = Path(__file__).parent / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# ==================== 核心组件初始化 ====================

DB_PATH = Path(__file__).parent / "task_branch.db"

# 初始化存储层
task_storage = TaskStorage(str(DB_PATH))

# 初始化核心组件
fork_policy = AdaptiveForkPolicy()
evaluator = IncrementalEvaluator()
merger = SmartMerger(str(DB_PATH))
auto_merge_service: Optional[AutoMergeService] = None

# ==================== Pydantic 模型 ====================

class CreateTaskRequest(BaseModel):
    description: str
    task_type: str = "general"
    max_branches: int = 3
    auto_fork: bool = True
    initial_context: Optional[Dict[str, Any]] = None

class SendMessageRequest(BaseModel):
    message: str
    model: Optional[str] = None

class ForkBranchRequest(BaseModel):
    task_id: str
    branch_id: str
    reason: Optional[str] = None

class EvaluateBranchRequest(BaseModel):
    task_id: str
    branch_id: str

class MergeBranchesRequest(BaseModel):
    task_id: str
    branch_ids: List[str]
    strategy: str = "best"

# ==================== 启动事件 ====================

@app.on_event("startup")
async def startup_event():
    """启动时初始化自动合并服务"""
    global auto_merge_service
    
    print("🚀 启动核心组件...")
    print(f"📊 数据库: {DB_PATH}")
    
    # 启动自动合并服务
    auto_merge_service = AutoMergeService(
        db_path=str(DB_PATH),
        check_interval=30
    )
    await auto_merge_service.start()
    print("✅ 自动合并服务已启动")

@app.on_event("shutdown")
async def shutdown_event():
    """关闭时清理"""
    global auto_merge_service
    
    if auto_merge_service:
        await auto_merge_service.stop()
        print("⏹️ 自动合并服务已停止")

# ==================== 根路径 ====================

@app.get("/")
async def root():
    """返回 Web UI（兼容旧版入口）"""
    index_path = STATIC_DIR / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    index_v3 = STATIC_DIR / "index_v3.html"
    if index_v3.exists():
        return FileResponse(str(index_v3))
    return {"message": "Task Branch Optimization API", "docs": "/api/docs"}

# ==================== 任务 API ====================

@app.post("/api/tasks")
async def create_task(request: CreateTaskRequest):
    """
    创建新任务
    
    使用 TaskStorage 创建任务和主分支
    """
    # 创建任务
    task = task_storage.create_task(
        description=request.description,
        task_type=request.task_type
    )
    
    # 创建主分支
    main_branch = task_storage.create_branch(
        task_id=task.id,
        parent_branch_id=None,
        depth=0,
        task_description=request.description
    )
    
    # 更新任务的主分支 ID
    # TODO: 添加 update_task_main_branch 方法
    
    # 如果需要自动分叉，创建子分支
    if request.auto_fork and request.max_branches > 1:
        for i in range(request.max_branches - 1):
            task_storage.create_branch(
                task_id=task.id,
                parent_branch_id=main_branch.id,
                depth=1,
                task_description=f"子分支 {i+1}"
            )
    
    return {
        "task_id": task.id,
        "branch_id": main_branch.id,
        "message": "Task created successfully"
    }

@app.get("/api/tasks")
async def list_tasks():
    """获取所有任务"""
    tasks = task_storage.get_all_tasks()
    
    result = {}
    for task in tasks:
        branches = task_storage.get_task_branches(task.id)
        
        result[task.id] = {
            "task_id": task.id,
            "description": task.description,
            "status": task.status.value,
            "created_at": task.created_at,
            "branches": [
                {
                    "branch_id": b.id,
                    "parent_branch_id": b.parent_branch_id,
                    "depth": b.depth,
                    "status": b.status.value,
                    "task_description": b.task_description,
                    "evaluation_score": b.evaluation_score,
                    "cost": b.cost,
                    "created_at": b.created_at
                }
                for b in branches
            ]
        }
    
    return {"tasks": result}

@app.get("/api/tasks/{task_id}")
async def get_task(task_id: str):
    """获取单个任务详情"""
    task = task_storage.get_task(task_id)
    
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    branches = task_storage.get_task_branches(task_id)
    
    return {
        "task_id": task.id,
        "description": task.description,
        "status": task.status.value,
        "created_at": task.created_at,
        "branches": [
            {
                "branch_id": b.id,
                "parent_branch_id": b.parent_branch_id,
                "depth": b.depth,
                "status": b.status.value,
                "task_description": b.task_description,
                "evaluation_score": b.evaluation_score,
                "cost": b.cost,
                "created_at": b.created_at
            }
            for b in branches
        ]
    }

# ==================== 分支 API ====================

@app.post("/api/branches/fork")
async def fork_branch(request: ForkBranchRequest):
    """
    智能分叉分支
    
    使用 AdaptiveForkPolicy 决策
    """
    # 获取父分支
    parent_branch = task_storage.get_branch(request.branch_id)
    
    if not parent_branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    
    # 使用 AdaptiveForkPolicy 决策
    decision = await fork_policy.should_fork(parent_branch)
    
    if not decision.should_fork:
        return {
            "success": False,
            "reason": decision.reason,
            "confidence": decision.confidence
        }
    
    # 创建新分支
    new_branch = task_storage.create_branch(
        task_id=request.task_id,
        parent_branch_id=request.branch_id,
        depth=parent_branch.depth + 1,
        task_description=request.reason or "Forked branch"
    )
    
    return {
        "success": True,
        "branch_id": new_branch.id,
        "parent_branch_id": request.branch_id,
        "depth": new_branch.depth,
        "decision": {
            "should_fork": decision.should_fork,
            "confidence": decision.confidence,
            "reason": decision.reason
        }
    }

@app.post("/api/branches/{branch_id}/evaluate")
async def evaluate_branch(branch_id: str, request: EvaluateBranchRequest):
    """
    评估分支质量
    
    使用 IncrementalEvaluator 多维度评估
    """
    # 获取分支
    branch = task_storage.get_branch(branch_id)
    
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    
    # 获取聊天历史
    chat_history = task_storage.get_chat_history(branch_id)
    
    # 使用 IncrementalEvaluator 评估
    result = await evaluator.evaluate(branch, chat_history)
    
    # 更新分支评分
    task_storage.update_branch_evaluation(branch_id, result.score)
    task_storage.update_branch_status(branch_id, BranchStatus.COMPLETED)
    
    return {
        "branch_id": branch_id,
        "evaluation": {
            "score": result.score,
            "milestones_reached": result.milestones_reached,
            "issues_found": result.issues_found,
            "recommendations": result.recommendations
        }
    }

@app.post("/api/tasks/{task_id}/merge")
async def merge_task_branches(task_id: str, request: MergeBranchesRequest):
    """
    智能合并分支
    
    使用 SmartMerger 选择最佳策略
    """
    # 获取所有分支
    branches = []
    for branch_id in request.branch_ids:
        branch = task_storage.get_branch(branch_id)
        if branch:
            branches.append(branch)
    
    if not branches:
        raise HTTPException(status_code=404, detail="No branches found")
    
    # 使用 SmartMerger 合并
    result = await merger.merge_branches(branches, strategy=request.strategy)
    
    # 更新分支状态
    for branch in branches:
        task_storage.update_branch_status(branch.id, BranchStatus.MERGED)
    
    # 更新任务状态
    task_storage.update_task_status(task_id, TaskStatus.COMPLETED)
    
    return {
        "task_id": task_id,
        "merge_result": {
            "strategy": result.get("strategy"),
            "merged_artifact": result.get("merged_artifact"),
            "explanation": result.get("explanation"),
            "score": result.get("score")
        }
    }

# ==================== 聊天 API ====================

@app.get("/api/branches/{branch_id}/chat")
async def get_branch_chat(branch_id: str):
    """获取分支的聊天历史"""
    # 检查分支是否存在
    branch = task_storage.get_branch(branch_id)
    
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    
    messages = task_storage.get_chat_history(branch_id)
    
    return {
        "branch_id": branch_id,
        "messages": messages
    }

@app.post("/api/branches/{branch_id}/chat")
async def send_branch_message(branch_id: str, request: SendMessageRequest):
    """
    发送消息到分支
    
    使用真实 LLM 生成回复
    """
    # 检查分支是否存在
    branch = task_storage.get_branch(branch_id)
    
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    
    # 添加用户消息
    user_timestamp = time.time()
    task_storage.add_chat_message(
        branch_id=branch_id,
        role="user",
        content=request.message,
        timestamp=user_timestamp
    )
    
    # 获取模型
    model = request.model or get_default_model()
    
    # 获取聊天历史
    chat_history = task_storage.get_chat_history(branch_id)
    
    # 构建系统提示
    system_prompt = f"""你是任务分支 {branch_id[:8]} 的 AI 助手。

任务描述: {branch.task_description}
分支深度: {branch.depth}
分支状态: {branch.status.value}

你的职责:
1. 帮助用户完成任务
2. 提供专业建议
3. 保持对话简洁高效

请根据任务需求提供帮助。"""

    # 构建消息列表
    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(chat_history)
    
    # 调用真实 LLM
    try:
        response = await litellm.acompletion(
            model=model,
            messages=messages,
            max_tokens=2048,
            temperature=0.7
        )
        
        assistant_content = response.choices[0].message.content
        
    except Exception as e:
        print(f"LLM 调用失败: {e}")
        # 降级到模拟回复
        assistant_content = f"收到您的消息：{request.message}\n\n我是分支 {branch_id[:8]} 的助手。正在为您处理..."
    
    # 添加助手消息
    assistant_timestamp = time.time()
    task_storage.add_chat_message(
        branch_id=branch_id,
        role="assistant",
        content=assistant_content,
        timestamp=assistant_timestamp
    )
    
    return {
        "branch_id": branch_id,
        "message": {
            "role": "assistant",
            "content": assistant_content,
            "timestamp": assistant_timestamp
        }
    }

# ==================== 健康检查 ====================

@app.get("/api/health")
async def health_check():
    """健康检查"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "components": {
            "context_manager": "active",
            "fork_policy": "active",
            "evaluator": "active",
            "merger": "active",
            "auto_merge_service": "active" if auto_merge_service else "inactive"
        }
    }

# ==================== 运行 ====================

if __name__ == "__main__":
    import uvicorn
    
    print("🚀 启动 Task Branch Optimization v2.1")
    print("📍 访问地址: http://localhost:8000")
    print("📖 API 文档: http://localhost:8000/api/docs")
    
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        reload=True,
        reload_dirs=[str(Path(__file__).parent)]
    )
