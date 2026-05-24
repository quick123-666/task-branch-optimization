# Task Branch Optimization v2.0 - 重构说明

## 🎯 重构目标

按照原始设计，实现真正的**任务分支系统**，而非简单的聊天会话。

---

## 📋 核心概念对比

### 原始设计 vs Web UI v1

| 概念 | 原始设计 | Web UI v1 |
|------|---------|----------|
| 分支 | 任务执行分支 | 聊天会话 |
| 用途 | 并行探索不同策略 | 新建对话 |
| 数据模型 | `TaskBranch` | 前端状态 |
| 持久化 | SQLite | 无 |
| 功能 | 评估、早停、合并 | 无 |

### Web UI v2 重构后

| 概念 | Web UI v2 |
|------|----------|
| 分支 | 任务执行分支 ✅ |
| 用途 | 并行探索不同策略 ✅ |
| 数据模型 | `TaskBranch` ✅ |
| 持久化 | SQLite ✅ |
| 功能 | 评估、早停、合并 ✅ |

---

## 🗂️ 新增文件

### 后端

| 文件 | 说明 |
|------|------|
| `backend_v2.py` | 重构后的后端 API |
| `start_v2.py` | 新版启动脚本 |

### 前端

| 文件 | 说明 |
|------|------|
| `static/index_v2.html` | 重构后的前端界面 |

### 启动器

| 文件 | 说明 |
|------|------|
| `start_task_branch_system.bat` | 一键启动脚本 |

---

## 🚀 启动方式

### 方法一：一键启动（推荐）
```cmd
双击 start_task_branch_system.bat
```

### 方法二：命令行启动
```bash
cd webui
python start_v2.py
```

### 方法三：手动启动
```bash
cd webui
uvicorn backend_v2:app --reload --port 8000
```

---

## 📊 界面说明

### 左侧栏 - 任务列表
- 显示所有任务
- 任务状态（等待中/运行中/已完成）
- 分支数量

### 主区域 - 分支视图
- 每个分支显示为卡片
- 显示分支状态、深度、评分、成本
- 操作按钮：评估、分叉、完成

### 合并结果
- 任务完成后显示合并结果
- 显示合并策略和合并分支数

---

## 🔧 API 接口

### 任务管理

```
POST /api/tasks                 # 创建任务
GET  /api/tasks                 # 列出所有任务
GET  /api/tasks/{task_id}       # 获取任务详情
DELETE /api/tasks/{task_id}     # 删除任务
POST /api/tasks/{task_id}/merge # 合并任务分支
```

### 分支管理

```
POST /api/branches/fork              # 手动分叉
GET  /api/branches/{branch_id}       # 获取分支详情
POST /api/branches/{branch_id}/evaluate # 评估分支
```

---

## 🎨 使用流程

### 1. 创建任务
```
点击"新建任务" → 输入描述 → 选择类型 → 创建
```

### 2. 自动分叉
```
系统自动创建 3-5 个并行分支
每个分支使用不同的策略
```

### 3. 评估分支
```
点击"评估"按钮 → 输入里程碑信息
系统返回评分和早停建议
```

### 4. 手动分叉
```
点击"分叉"按钮 → 创建新的子分支
继承父分支的上下文
```

### 5. 合并任务
```
点击"合并所有分支" → 选择策略
系统合并所有活跃分支
```

---

## 📈 分支状态说明

| 状态 | 说明 | 颜色 |
|------|------|------|
| active | 活跃中 | 蓝色 |
| completed | 已完成 | 绿色 |
| merged | 已合并 | 紫色 |
| pruned | 已剪枝（早停） | 红色 |

---

## 🔄 合并策略

| 策略 | 说明 |
|------|------|
| best | 选择评分最高的分支 |
| partial | 提取每个分支的优秀部分，LLM 融合 |
| fusion | 所有分支产出物 LLM 融合 |

---

## 🆚 版本对比

### Web UI v1（旧版）
- ❌ 分支 = 聊天会话
- ❌ 无后端持久化
- ❌ 无评估、早停、合并功能
- ✅ 界面简洁

### Web UI v2（新版）
- ✅ 分支 = 任务执行分支
- ✅ SQLite 持久化
- ✅ 完整的评估、早停、合并功能
- ✅ 符合原始设计理念
- ✅ 支持多种任务类型

---

## 🎯 后续优化

1. **前端优化**
   - 添加分支执行进度动画
   - 实时显示评估过程
   - 支持分支对比视图

2. **后端优化**
   - 添加 WebSocket 实时推送
   - 支持任务暂停/恢复
   - 添加成本预估

3. **功能扩展**
   - 支持自定义策略
   - 添加分支可视化树
   - 支持分支回滚

---

## 📝 开发日志

**2026-05-23 12:20**
- 重构后端 API（backend_v2.py）
- 重构前端界面（index_v2.html）
- 创建启动脚本
- 编写重构说明文档

---

## 🔗 相关文件

- `src/task_branch/models.py` - 数据模型定义
- `src/task_branch/adaptive_fork_policy.py` - 自适应分叉策略
- `src/task_branch/incremental_evaluator.py` - 增量评估器
- `src/task_branch/smart_merger.py` - 智能合并器
- `src/task_branch/context_manager.py` - 上下文管理器

---

**重构完成！** 🎉

启动方式：双击 `start_task_branch_system.bat`
