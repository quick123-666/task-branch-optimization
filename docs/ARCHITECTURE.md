# 系统架构文档

> Task Branch Optimization v2.0 系统设计、模块交互、数据流

## 📋 目录

1. [系统概述](#系统概述)
2. [核心模块](#核心模块)
3. [数据流](#数据流)
4. [模块交互](#模块交互)
5. [数据库设计](#数据库设计)
6. [扩展点](#扩展点)

---

## 🎯 系统概述

### 设计理念

受 `git worktree` 和 `AutoMerge` 启发，Task Branch Optimization 采用**多路分叉 + 增量评估 + 智能合并**的架构：

```
任务开始
    ↓
[根分支] 执行任务
    ↓
分叉策略决策: 是否分叉？
    ├─ 是 → 创建 3-5 个子分支（并行执行）
    └─ 否 → 继续当前分支
    ↓
[子分支 1, 2, 3, ...] 并行执行
    ↓
增量评估（里程碑评估 + 早停）
    ↓
智能合并（提取优点 → LLM 融合）
    ↓
最终方案
```

### 核心优势

1. **并行探索** - 同时尝试多种方案，提高找到最优解的概率
2. **早停机制** - 低质量分支及时终止，节省资源
3. **知识共享** - 分支间共享洞察，避免重复错误
4. **智能合并** - LLM 辅助融合多分支优点

---

## 🧱 核心模块

### 1. `models.py` - 数据模型

定义所有数据结构，使用 `pydantic` 进行类型验证。

**核心类**：

| 类 | 说明 |
|------|------|
| `TaskBranch` | 任务分支（核心实体） |
| `EvaluationResult` | 评估结果 |
| `ForkDecision` | 分叉决策 |
| `MergeRecord` | 合并记录 |
| `Fact` | 知识事实 |
| `Budget` | 预算配置 |

**类图**（简化）：

```
TaskBranch
├── id: str
├── task_id: str
├── parent_id: Optional[str]
├── depth: int
├── status: BranchStatus
├── evaluation: Optional[EvaluationResult]
├── evaluation_history: List[EvaluationResult]
├── context: ContextSnapshot
├── budget: Optional[Budget]
└── methods: evaluate(), merge(), fork()

EvaluationResult
├── score: float
├── confidence: float
├── reasoning: str
└── should_stop: bool
```

### 2. `AdaptiveForkPolicy` - 分叉策略

决策是否分叉新分支。

**决策流程**：

```python
should_fork(branch: TaskBranch) -> ForkDecision:
    1. 检查深度 (depth >= max_depth → 不分叉)
    2. 检查预算 (成本/Token/时间超限 → 不分叉)
    3. 检查置信度 (confidence >= 0.7 → 不分叉)
    4. LLM 辅助决策 (调用 litellm → 返回决策)
```

**配置参数**：

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `max_depth` | 3 | 最大分叉深度 |
| `max_branches` | 5 | 最大分支数 |
| `llm_model` | `anthropic/claude-sonnet-4-20250514` | LLM 模型 |

### 3. `IncrementalEvaluator` - 增量评估器

每个里程碑后评估分支质量。

**评估维度**：

| 维度 | 权重 | 说明 |
|------|------|------|
| `correctness` | 0.4 | 正确性 |
| `completeness` | 0.3 | 完整性 |
| `efficiency` | 0.2 | 效率 |
| `maintainability` | 0.1 | 可维护性 |

**早停条件**：

1. 最近 3 次评估评分持续下降
2. 当前评分 < 3.0

### 4. `SmartMerger` - 智能合并器

合并多个分支的产出物。

**合并策略**：

| 策略 | 说明 | 适用场景 |
|------|------|---------|
| `best` | 选择评分最高的分支 | 分支质量差异大 |
| `partial` | 提取每个分支的优秀部分，LLM 融合 | 各分支有不同优点 |
| `fusion` | 所有产出物 LLM 融合 | 需要完全重新生成 |

### 5. `ContextManager` - 上下文管理器

管理分支间知识共享。

**上下文分层**：

```
ContextSnapshot
├── private: Dict    # 私有上下文（不共享）
│   ├── messages: List  # 对话历史
│   └── artifacts: List # 产出物
├── shared: Dict     # 共享上下文（所有分支共享）
│   ├── facts: List[Fact]      # 发现的事实
│   ├── constraints: List[str]  # 约束条件
│   └── avoid: List[str]       # 避免项
└── inherited: Dict  # 继承上下文（从父/兄弟分支）
    ├── parent_facts: List[Fact]
    └── sibling_insights: List[str]
```

---

## 📊 数据流

### 任务执行流程

```
用户调用 main.py
    ↓
创建 TaskBranch (根分支)
    ↓
AdaptiveForkPolicy.should_fork() 决策是否分叉
    ↓
如果分叉:
    创建 3-5 个 TaskBranch (子分支)
    并行执行每个子分支
    ↓
    每个子分支:
        - 执行任务（调用 LLM）
        - 到达里程碑 → IncrementalEvaluator.evaluate_milestone()
        - 如果 should_stop → 终止分支
    ↓
SmartMerger.merge_branches() 合并所有分支
    ↓
输出最终方案
```

### 数据库写入流程

```
1. 分支评估后:
   IncrementalEvaluator.save_evaluation()
       ↓
   INSERT INTO branch_evaluations

2. 分支合并后:
   SmartMerger._save_merge_record()
       ↓
   INSERT INTO branch_merges

3. 发现新知识:
   ContextManager.update_shared_context()
       ↓
   INSERT INTO branch_knowledge
```

---

## 🔗 模块交互

### 时序图（简化）

```mermaid
sequenceDiagram
    participant User as 用户
    participant Main as main.py
    participant Policy as AdaptiveForkPolicy
    participant Eval as IncrementalEvaluator
    participant Merger as SmartMerger
    participant Context as ContextManager
    participant LLM as litellm

    User->>Main: 输入任务描述
    Main->>Main: 创建根分支
    
    loop 每个里程碑
        Main->>Policy: should_fork(branch)
        Policy->>LLM: 调用 LLM 决策
        LLM-->>Policy: 决策结果
        Policy-->>Main: ForkDecision
        
        alt 需要分叉
            Main->>Main: 创建子分支（并行）
        end
        
        Main->>Eval: evaluate_milestone(branch, milestone)
        Eval->>LLM: 调用 LLM 评估
        LLM-->>Eval: 评估评分
        Eval-->>Main: EvaluationResult
        
        alt 早停触发
            Main->>Main: 终止分支
        end
    end
    
    Main->>Merger: merge_branches(branches, strategy)
    Merger->>LLM: 调用 LLM 融合
    LLM-->>Merger: 融合结果
    Merger-->>Main: 最终方案
    
    Main->>User: 输出最终方案
```

### 模块依赖关系

```
main.py
    ├── task_branch.AdaptiveForkPolicy
    ├── task_branch.IncrementalEvaluator
    ├── task_branch.SmartMerger
    └── task_branch.ContextManager

task_branch.AdaptiveForkPolicy
    └── task_branch.models (TaskBranch, ForkDecision)

task_branch.IncrementalEvaluator
    └── task_branch.models (TaskBranch, EvaluationResult)

task_branch.SmartMerger
    └── task_branch.models (TaskBranch, MergeRecord)

task_branch.ContextManager
    └── task_branch.models (TaskBranch, ContextSnapshot, Fact)
```

---

## 💾 数据库设计

### ER 图（简化）

```
+-------------------+       +-------------------+       +-------------------+
| branch_evaluations|       | branch_merges    |       | branch_knowledge |
+-------------------+       +-------------------+       +-------------------+
| id (PK)          |       | id (PK)          |       | id (PK)          |
| task_id (FK)     |       | task_id (FK)     |       | knowledge_type   |
| branch_id (FK)   |       | merged_branch_ids |       | content          |
| score            |       | merge_strategy    |       | confidence       |
| confidence       |       | final_artifact   |       | source_branch_id |
| reasoning        |       | created_at        |       | created_at       |
| created_at       |       +-------------------+       +-------------------+
+-------------------+
```

### 索引

| 表 | 索引 | 用途 |
|------|------|------|
| `branch_evaluations` | `idx_evaluations_task` | 按任务查询 |
| `branch_evaluations` | `idx_evaluations_score` | 按评分排序 |
| `branch_merges` | `idx_merges_task` | 按任务查询 |
| `branch_knowledge` | `idx_knowledge_type` | 按类型过滤 |

---

## 🔌 扩展点

### 1. 自定义分叉策略

继承 `AdaptiveForkPolicy`，重写 `should_fork()` 方法：

```python
class CustomForkPolicy(AdaptiveForkPolicy):
    async def should_fork(self, branch: TaskBranch) -> ForkDecision:
        # 自定义决策逻辑
        if some_condition:
            return ForkDecision(should_fork=True, ...)
        return await super().should_fork(branch)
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
        "custom_metric": 0.1  # 新增自定义维度
    }
)
```

### 3. 自定义合并策略

继承 `SmartMerger`，重写 `merge_branches()` 方法：

```python
class CustomMerger(SmartMerger):
    async def merge_branches(
        self, 
        branches: List[TaskBranch],
        strategy: str = "custom"
    ) -> Dict:
        # 自定义合并逻辑
        ...
```

### 4. 接入其他 LLM

修改 `litellm` 模型名称：

```python
policy = AdaptiveForkPolicy(
    llm_model="openai/gpt-4o"  # 使用 OpenAI GPT-4o
)
```

支持的 LLM 列表：https://docs.litellm.ai/docs/providers

---

## 📈 性能优化

### 1. 数据库优化

- 添加索引（已完成）
- 定期清理旧数据（`tools/db_cleanup.py`）
- 使用 `WAL` 模式提高并发性能

```python
# 启用 WAL 模式
conn = sqlite3.connect("task_branch.db")
conn.execute("PRAGMA journal_mode=WAL")
```

### 2. LLM 调用优化

- 使用 `litellm` 缓存（减少重复调用）
- 降低 `max_tokens` 和 `temperature`
- 批量调用（如果可能）

### 3. 并行执行优化

- 使用 `asyncio.gather()` 并行评估多个分支
- 设置超时（避免单个分支卡死）

```python
import asyncio

await asyncio.gather(
    evaluator.evaluate_milestone(b1, m1),
    evaluator.evaluate_milestone(b2, m2),
    timeout=60  # 60 秒超时
)
```

---

## 🔒 安全考虑

### 1. LLM 输出验证

- 使用 `pypydantic` 验证 LLM 返回的 JSON
- 检查必需字段是否存在

### 2. 数据库安全

- 使用参数化查询（防止 SQL 注入）
- 定期备份数据库

### 3. API Key 管理

- 不要硬编码 API Key
- 使用环境变量或密钥管理服务

```python
import os

llm_model = os.getenv("LITELLM_MODEL", "anthropic/claude-sonnet-4-20250514")
```

---

## 📚 参考文献

1. **AutoMerge 论文** - 灵感来源
2. **git worktree 文档** - 分支管理设计
3. **litellm 文档** - 统一 LLM 调用
4. **pydantic 文档** - 数据验证

---

**最后更新**: 2026-05-22
