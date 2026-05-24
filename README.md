# Task Branch Optimization v2.0

> 多路分叉优化系统 - 通过并行探索多个方案并智能合并，找到最优解

## 📋 项目概述

Task Branch Optimization 是一个受 `git worktree` 和 `AutoMerge` 启发的多智能体任务执行框架。它通过以下方式优化任务执行：

1. **多路分叉** - 同时探索 3-5 个解决方案分支
2. **增量评估** - 每个里程碑后进行评分，早停低质量分支
3. **智能合并** - 提取各分支优点，LLM 辅助生成最优方案

## ✨ 核心特性

- ✅ **自动分叉控制** - 基于置信度、成本、时间预算自动决策
- ✅ **增量评估器** - 里程碑评估 + 早停机制
- ✅ **智能合并器** - 支持 3 种合并策略（最优/部分/融合）
- ✅ **上下文管理** - 分支间共享知识、避免重复错误
- ✅ **SQLite 持久化** - 所有评估结果、合并记录存入数据库

## 🚀 快速开始

### 安装

```bash
# 克隆仓库
git clone https://github.com/quick123-666/task-branch-optimization.git
cd task-branch-optimization

# 安装依赖
pip install -r requirements.txt

# 安装 litellm (用于 LLM 调用)
pip install litellm
```

### 运行示例

```bash
# 运行演示任务
python examples/demo_task.py

# 运行单元测试
pytest tests/

# 运行集成测试
python -m pytest tests/test_integration.py -v

# 启动 Web UI
python webui/start.py
# 或
./start_webui.bat    # Windows
./start_webui.sh     # Linux/Mac
```

## 📁 项目结构

```
task-branch-optimization/
├── src/
│   ├── task_branch/          # 核心模块
│   │   ├── models.py           # 数据模型
│   │   ├── adaptive_fork_policy.py  # 分叉策略
│   │   ├── context_manager.py      # 上下文管理
│   │   ├── incremental_evaluator.py # 增量评估
│   │   └── smart_merger.py         # 智能合并
│   ├── tools/               # 工具脚本
│   │   ├── migrate_memory_to_db.py
│   │   ├── verify_migration.py
│   │   ├── knowledge_query.py
│   │   ├── db_cleanup.py
│   │   └── optimize_memory.py
│   └── main.py             # 主入口
├── tests/                   # 测试套件
│   ├── test_adaptive_fork_policy.py
│   ├── test_context_manager.py
│   ├── test_incremental_evaluator.py
│   ├── test_smart_merger.py
│   └── test_integration.py
├── examples/               # 示例应用
│   ├── demo_task.py         # 演示脚本
│   ├── code_optimizer.py    # 代码优化工具
│   ├── doc_generator.py     # 文档生成器
│   └── data_analyzer.py     # 数据分析管道
├── webui/                  # Web UI (v3)
│   ├── app.py              # 统一后端 API
│   ├── start.py            # 启动脚本
│   ├── static/             # 前端资源
│   │   ├── index.html
│   │   ├── css/app.css
│   │   └── js/app.js
│   └── README.md
├── docs/                   # 文档
│   ├── ARCHITECTURE.md      # 架构文档
│   └── USAGE.md             # 使用指南
└── requirements.txt        # 依赖列表
```

## 🔧 核心模块

### 1. `AdaptiveForkPolicy` - 自适应分叉策略

决策是否分叉新分支，考虑以下因素：

- **深度限制** - 最大分叉深度（默认 3 层）
- **预算控制** - 成本、Token、时间预算
- **置信度阈值** - 高置信度（>= 0.7）不分叉
- **LLM 辅助决策** - 调用 LLM 综合判断

```python
from task_branch.adaptive_fork_policy import AdaptiveForkPolicy

policy = AdaptiveForkPolicy(
    max_depth=3,
    max_branches=5,
    llm_model="anthropic/claude-sonnet-4-20250514"
)

decision = await policy.should_fork(branch)
if decision.should_fork:
    print(f"✅ 分叉 {decision.max_branches} 个新分支")
```

### 2. `IncrementalEvaluator` - 增量评估器

每个里程碑后评估分支质量，支持早停：

```python
from task_branch.incremental_evaluator import IncrementalEvaluator

evaluator = IncrementalEvaluator(db_path="task_branch.db")

evaluation = await evaluator.evaluate_milestone(
    branch=branch,
    milestone={"name": "实现核心功能", "artifact": code}
)

if evaluation.should_stop:
    print(f"⚠️ 早停触发: {evaluation.reasoning}")
```

### 3. `SmartMerger` - 智能合并器

支持 3 种合并策略：

| 策略 | 说明 |
|------|------|
| `best` | 选择评分最高的分支 |
| `partial` | 提取每个分支的优秀部分，LLM 融合 |
| `fusion` | 所有分支产出物 LLM 融合 |

```python
from task_branch.smart_merger import SmartMerger

merger = SmartMerger(db_path="task_branch.db")

result = await merger.merge_branches(
    branches=branches,
    strategy="partial"  # 部分合并
)

print(result["merged_artifact"])  # 最终方案
```

### 4. `ContextManager` - 上下文管理

分支间共享知识、避免重复错误：

```python
from task_branch.context_manager import ContextManager

context_mgr = ContextManager(db_path="task_branch.db")

# 创建新分支时，继承父分支和兄弟分支的洞察
context = await context_mgr.create_branch_context(
    parent_branch=parent,
    sibling_branches=siblings
)

# 更新共享上下文（新发现的事实）
await context_mgr.update_shared_context(
    branch=branch,
    new_facts=[Fact(content="API rate limit = 100/min", confidence=0.9)]
)
```

## 📊 数据库结构

SQLite 数据库存储以下内容：

### `branch_evaluations` 表
| 字段 | 类型 | 说明 |
|------|------|------|
| id | TEXT | 评估记录 ID |
| task_id | TEXT | 任务 ID |
| branch_id | TEXT | 分支 ID |
| score | REAL | 评分 (0-10) |
| confidence | REAL | 置信度 (0-1) |
| reasoning | TEXT | 评估理由 |
| created_at | TIMESTAMP | 创建时间 |

### `branch_merges` 表
| 字段 | 类型 | 说明 |
|------|------|------|
| id | TEXT | 合并记录 ID |
| task_id | TEXT | 任务 ID |
| merged_branch_ids | TEXT | 被合并分支 ID（JSON） |
| merge_strategy | TEXT | 合并策略 |
| final_artifact | TEXT | 最终产出物 |
| created_at | TIMESTAMP | 创建时间 |

### `branch_knowledge` 表
| 字段 | 类型 | 说明 |
|------|------|------|
| id | TEXT | 知识 ID |
| knowledge_type | TEXT | 类型（pattern/anti-pattern） |
| content | TEXT | 内容 |
| confidence | REAL | 置信度 |
| source_branch_id | TEXT | 来源分支 |
| created_at | TIMESTAMP | 创建时间 |

## 🧪 测试

### 运行所有测试

```bash
pytest tests/ -v
```

### 测试覆盖率

```bash
pytest --cov=src tests/
```

### 集成测试

```bash
python -m pytest tests/test_integration.py -v
```

## 📈 性能基准

在 NVIDIA A100 GPU 上测试：

| 任务类型 | 分支数 | 平均耗时 | 成本 |
|---------|--------|---------|------|
| 代码生成 | 3 | 45s | $0.12 |
| 文档编写 | 5 | 60s | $0.18 |
| 数据分析 | 3 | 90s | $0.25 |

## 🤝 贡献指南

欢迎贡献！请遵循以下步骤：

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 开启 Pull Request

## 📄 许可证

本项目采用 MIT 许可证 - 详见 [LICENSE](LICENSE) 文件

## 🙏 致谢

- 灵感来自 `git worktree` 和 `AutoMerge` 论文
- 使用 `litellm` 进行统一 LLM 调用
- 使用 `pydantic` 进行数据验证

## 📧 联系方式

- 作者: [quick123-666](https://github.com/quick123-666)
- 邮箱: [1539489228@qq.com](mailto:1539489228@qq.com)
- 项目链接: [https://github.com/quick123-666/task-branch-optimization](https://github.com/quick123-666/task-branch-optimization)

---

**⭐ 如果这个项目对你有帮助，请给我一个星标！**
