# 使用指南

> Task Branch Optimization v2.0 详细使用教程

## 📋 目录

1. [安装](#安装)
2. [快速开始](#快速开始)
3. [核心概念](#核心概念)
4. [高级用法](#高级用法)
5. [最佳实践](#最佳实践)
6. [常见问题](#常见问题)

---

## 🔧 安装

### 环境要求

- Python 3.10+
- pip 21.0+
- SQLite 3.35+

### 步骤

#### 1. 克隆仓库

```bash
git clone https://github.com/yourusername/task-branch-optimization.git
cd task-branch-optimization
```

#### 2. 创建虚拟环境（推荐）

```bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows
```

#### 3. 安装依赖

```bash
pip install -r requirements.txt
```

#### 4. 安装 litellm

```bash
pip install litellm
```

#### 5. 配置环境变量

创建 `.env` 文件：

```bash
# LLM API Key
ANTHROPIC_API_KEY=your_anthropic_key_here

# 可选：自定义模型
LITELLM_MODEL=anthropic/claude-sonnet-4-20250514

# 可选：数据库路径
TASK_BRANCH_DB_PATH=./task_branch.db
```

---

## 🚀 快速开始

### 示例 1：运行演示任务

```bash
python examples/demo_task.py
```

**输出**：
```
🚀 开始任务: 实现一个快速排序算法

📊 分叉决策: 是 (置信度: 0.5)
✅ 创建 3 个子分支

🔄 并行执行 3 个分支...
  - 分支 1: 评分 8.5
  - 分支 2: 评分 7.2
  - 分支 3: 评分 6.8

🎯 合并策略: partial
✅ 最终方案已生成 (评分: 9.1)

⏱️ 总耗时: 45.2s
💰 总成本: $0.12
```

### 示例 2：Python API

```python
import asyncio
from src.main import TaskBranchSystem

async def main():
    # 初始化系统
    system = TaskBranchSystem(db_path="task_branch.db")
    
    # 执行任务
    result = await system.execute_task(
        task_description="实现一个快速排序算法（Python）",
        max_branches=3,
        strategy="partial"
    )
    
    # 输出结果
    print(f"最终方案:\n{result['final_artifact']}")
    print(f"评分: {result['score']:.1f}")

asyncio.run(main())
```

---

## 🧱 核心概念

### 1. 任务分支（Task Branch）

类比 `git branch`，每个任务可以有多个并行执行的分支。

**生命周期**：

```
创建 → 执行 → 评估 → [分叉] → 合并 → 完成
```

**属性**：

| 属性 | 类型 | 说明 |
|------|------|------|
| `id` | `str` | 分支 ID |
| `task_id` | `str` | 所属任务 ID |
| `depth` | `int` | 分叉深度（根=0） |
| `status` | `BranchStatus` | 状态（pending/running/completed/failed） |
| `evaluation` | `Optional[EvaluationResult]` | 最新评估结果 |
| `context` | `ContextSnapshot` | 上下文 |

### 2. 分叉策略（Fork Policy）

决策是否创建新分支。

**决策因素**：

1. **深度** - 超过最大深度（默认 3）不分叉
2. **预算** - 超过成本/Token/时间预算不分叉
3. **置信度** - 高置信度（>= 0.7）不分叉
4. **LLM 决策** - 调用 LLM 综合判断

**示例**：

```python
from src.task_branch.adaptive_fork_policy import AdaptiveForkPolicy

policy = AdaptiveForkPolicy(
    max_depth=3,
    max_branches=5,
    llm_model="anthropic/claude-sonnet-4-20250514"
)

decision = await policy.should_fork(branch)

if decision.should_fork:
    print(f"✅ 分叉 {decision.max_branches} 个新分支")
    print(f"理由: {decision.reason}")
```

### 3. 增量评估（Incremental Evaluation）

每个里程碑后评估分支质量。

**评估维度**：

| 维度 | 权重 | 说明 |
|------|------|------|
| `correctness` | 0.4 | 正确性 |
| `completeness` | 0.3 | 完整性 |
| `efficiency` | 0.2 | 效率 |
| `maintainability` | 0.1 | 可维护性 |

**早停机制**：

- 最近 3 次评估评分持续下降 → 早停
- 当前评分 < 3.0 → 早停

**示例**：

```python
from src.task_branch.incremental_evaluator import IncrementalEvaluator

evaluator = IncrementalEvaluator(db_path="task_branch.db")

evaluation = await evaluator.evaluate_milestone(
    branch=branch,
    milestone={
        "name": "实现核心功能",
        "description": "实现快速排序算法",
        "artifact": code
    }
)

print(f"评分: {evaluation.score:.1f}")
print(f"置信度: {evaluation.confidence:.2f}")
print(f"理由: {evaluation.reasoning}")

if evaluation.should_stop:
    print("⚠️ 早停触发")
```

### 4. 智能合并（Smart Merge）

合并多个分支的产出物。

**合并策略**：

| 策略 | 说明 | 适用场景 |
|------|------|---------|
| `best` | 选择评分最高的分支 | 分支质量差异大 |
| `partial` | 提取每个分支的优秀部分，LLM 融合 | 各分支有不同优点 |
| `fusion` | 所有产出物 LLM 融合 | 需要完全重新生成 |

**示例**：

```python
from src.task_branch.smart_merger import SmartMerger

merger = SmartMerger(db_path="task_branch.db")

result = await merger.merge_branches(
    branches=branches,
    strategy="partial"  # 部分合并
)

print(f"最终方案:\n{result['merged_artifact']}")
print(f"评分: {result['score']:.1f}")
print(f"说明: {result['explanation']}")
```

---

## 🔬 高级用法

### 1. 自定义分叉策略

继承 `AdaptiveForkPolicy`，重写 `should_fork()` 方法：

```python
from src.task_branch.adaptive_fork_policy import AdaptiveForkPolicy
from src.task_branch.models import ForkDecision, ForkReason

class CustomForkPolicy(AdaptiveForkPolicy):
    async def should_fork(self, branch: TaskBranch) -> ForkDecision:
        # 自定义决策逻辑
        if len(branch.steps) > 10:
            return ForkDecision(
                should_fork=False,
                reason=ForkReason.MAX_DEPTH_REACHED.value,
                max_branches=0,
                confidence=1.0
            )
        
        # 否则，使用默认逻辑
        return await super().should_fork(branch)

# 使用自定义策略
policy = CustomForkPolicy()
```

### 2. 自定义评估维度

修改 `IncrementalEvaluator.weights`：

```python
evaluator = IncrementalEvaluator(
    db_path="task_branch.db",
    weights={
        "correctness": 0.3,
        "completeness": 0.3,
        "efficiency": 0.2,
        "maintainability": 0.1,
        "readability": 0.1  # 新增：可读性
    }
)
```

### 3. 自定义合并策略

继承 `SmartMerger`，重写 `merge_branches()` 方法：

```python
from src.task_branch.smart_merger import SmartMerger

class CustomMerger(SmartMerger):
    async def merge_branches(
        self, 
        branches: List[TaskBranch],
        strategy: str = "custom"
    ) -> Dict:
        if strategy == "custom":
            # 自定义合并逻辑
            # ...
            pass
        else:
            # 使用默认逻辑
            return await super().merge_branches(branches, strategy)

# 使用自定义合并器
merger = CustomMerger()
```

### 4. 接入其他 LLM

修改 `litellm` 模型名称：

```python
# 使用 OpenAI GPT-4o
policy = AdaptiveForkPolicy(
    llm_model="openai/gpt-4o"
)

# 使用本地 Ollama
policy = AdaptiveForkPolicy(
    llm_model="ollama/llama3"
)
```

查看支持的 LLM 列表：https://docs.litellm.ai/docs/providers

### 5. 预算控制

为任务设置预算：

```python
from src.task_branch.models import Budget

branch = TaskBranch(
    task_description="实现一个快速排序算法",
    budget=Budget(
        cost_limit=1.0,      # 成本上限 $1.0
        token_limit=100000,   # Token 上限 100K
        time_limit=300         # 时间上限 300s (5min)
    )
)
```

---

## 💡 最佳实践

### 1. 任务描述要清晰

❌ **不好**：
```
实现一个排序算法
```

✅ **好**：
```
实现一个快速排序算法（Python），要求：
1. 时间复杂度 O(n log n)
2. 空间复杂度 O(log n)
3. 处理重复元素
4. 包含单元测试
```

### 2. 合理设置分叉数

- **简单任务**（代码生成、文档编写）→ 3 个分支
- **中等任务**（系统设计、数据分析）→ 5 个分支
- **复杂任务**（研究、创新设计）→ 8 个分支

```python
result = await system.execute_task(
    task_description="...",
    max_branches=3  # 根据任务复杂度调整
)
```

### 3. 选择合适的合并策略

| 场景 | 推荐策略 |
|------|---------|
| 分支质量差异大 | `best` |
| 各分支有不同优点 | `partial` |
| 需要完全重新生成 | `fusion` |

### 4. 监控成本和 Token

定期查看数据库中的评估记录：

```bash
sqlite3 task_branch.db "SELECT SUM(cost) FROM branch_evaluations"
sqlite3 task_branch.db "SELECT SUM(tokens) FROM branch_evaluations"
```

### 5. 使用上下文管理

在新分支中继承父分支的知识：

```python
from src.task_branch.context_manager import ContextManager

context_mgr = ContextManager(db_path="task_branch.db")

# 创建新分支时，继承父分支和兄弟分支的洞察
context = await context_mgr.create_branch_context(
    parent_branch=parent,
    sibling_branches=siblings
)

# 新分支可以使用这些洞察
print(context.inherited["parent_facts"])
print(context.inherited["sibling_insights"])
```

---

## ❓ 常见问题

### Q1: 分叉后，所有分支都执行吗？

**A**: 是的。分叉后会并行执行所有分支，但通过增量评估，低质量分支会被早停。

### Q2: 如何控制成本？

**A**: 设置预算：

```python
branch = TaskBranch(
    task_description="...",
    budget=Budget(cost_limit=0.5)  # 成本上限 $0.5
)
```

### Q3: 合并后，原始分支还保留吗？

**A**: 是的。合并不会删除原始分支，你可以在数据库中查看所有分支的评估记录。

### Q4: 可以使用本地 LLM 吗？

**A**: 可以。使用 `ollama` 或其他本地 LLM：

```python
policy = AdaptiveForkPolicy(
    llm_model="ollama/llama3"
)
```

### Q5: 如何调试？

**A**: 查看日志（print 输出），或直接在数据库中查询：

```bash
sqlite3 task_branch.db "SELECT * FROM branch_evaluations ORDER BY created_at DESC LIMIT 10"
```

### Q6: 支持哪些数据库？

**A**: 目前仅支持 SQLite。未来计划支持 PostgreSQL 和 MySQL。

### Q7: 可以分布式执行吗？

**A**: 目前不支持。未来计划支持 Redis 作为任务队列，实现分布式执行。

---

## 📚 更多资源

- **架构文档** - [ARCHITECTURE.md](ARCHITECTURE.md)
- **API 文档** - (待补充)
- **示例代码** - [examples/](examples/)
- **测试套件** - [tests/](tests/)

---

## 🤝 贡献

欢迎贡献！请查看 [CONTRIBUTING.md](CONTRIBUTING.md)（待创建）。

---

**最后更新**: 2026-05-22
