# Task Branch Optimization v2.0 - 自动合并功能说明

## ✅ 已实现自动合并功能！

---

## 🎯 功能概述

系统会在以下情况**自动触发合并**：

| 触发条件 | 说明 | 优先级 |
|---------|------|--------|
| **所有分支完成** | 所有活跃分支都已完成或剪枝 | 高 |
| **评分达到阈值** | 有分支评分 >= 8.0 | 高 |
| **大部分分支完成** | > 80% 分支已完成 | 中 |
| **超过时间限制** | 超过 60 秒 | 低 |

---

## 🔧 工作原理

### 1. 自动监控流程

```
创建任务
    ↓
启动自动合并监控
    ↓
每 5 秒检查一次
    ↓
满足条件？
    ├─ 是 → 执行自动合并 → 完成
    └─ 否 → 继续监控
```

### 2. 监控参数

```python
AutoMergeService(
    merge_strategy="partial",   # 合并策略
    auto_merge_delay=30,        # 自动合并延迟（秒）
    min_branches=2,             # 最少分支数
    score_threshold=8.0         # 评分阈值
)
```

---

## 📊 使用方式

### 方式一：完全自动（推荐）

创建任务后，系统会自动监控并合并：

```javascript
// 前端创建任务时，自动启动监控
POST /api/tasks
{
    "description": "优化代码性能",
    "task_type": "code_optimization",
    "auto_fork": true,
    "max_branches": 3
}

// 系统自动：
// 1. 创建 3 个并行分支
// 2. 监控分支状态
// 3. 满足条件时自动合并
// 4. 返回最终结果
```

### 方式二：手动触发

用户也可以手动触发自动合并：

```javascript
POST /api/tasks/{task_id}/auto-merge

// 系统会智能判断是否满足条件
// 如果满足则立即合并
```

### 方式三：传统手动合并

保留原有的手动合并功能：

```javascript
POST /api/tasks/{task_id}/merge
{
    "strategy": "partial"  // best / partial / fusion
}
```

---

## 🎨 界面展示

### 分支状态显示

```
┌─────────────────────────────────────────┐
│  🌿 分支1: 性能优化      [活跃]         │
│  ┌─────┬─────┬─────┐                   │
│  │深度│评分│成本│                      │
│  │  1  │ 8.5│0.02│                      │
│  └─────┴─────┴─────┘                   │
│  [评估] [分叉] [完成]                   │
└─────────────────────────────────────────┘

当评分达到 8.0 或所有分支完成时，
系统会自动合并！
```

### 前端按钮

```
[合并所有分支] [自动合并]
     ↓              ↓
  手动选择策略    系统智能判断
```

---

## 📈 性能优化

### 后台异步监控

```python
# 不阻塞主线程
asyncio.create_task(
    auto_merge_service.start_monitoring(task_id, ...)
)
```

### 智能判断逻辑

```python
async def _should_auto_merge(task, monitor_info):
    # 条件 1: 所有分支完成
    if len(active_branches) == 0 and len(completed_branches) >= 2:
        return True, "所有分支已完成"
    
    # 条件 2: 评分达到阈值
    if max_score >= 8.0:
        return True, f"评分达到阈值（{max_score}）"
    
    # 条件 3: 大部分分支完成
    if len(completed_branches) >= len(branches) * 0.8:
        return True, "大部分分支已完成"
    
    return False, ""
```

---

## 🔄 合并策略

### partial（部分合并）- 默认

```
分支1 (评分 8.5) → 提取优秀部分
分支2 (评分 7.8) → 提取优秀部分
分支3 (评分 9.0) → 提取优秀部分
        ↓
    LLM 融合
        ↓
    最终方案
```

### best（最优分支）

```
分支1 (评分 8.5)
分支2 (评分 7.8)
分支3 (评分 9.0) ← 最优
        ↓
    直接采用分支3
```

### fusion（完全融合）

```
分支1 产出物
分支2 产出物
分支3 产出物
        ↓
    LLM 完全融合
        ↓
    创新方案
```

---

## 🎯 测试方法

### 1. 创建任务

```bash
curl -X POST http://localhost:8000/api/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "description": "测试自动合并",
    "task_type": "general",
    "auto_fork": true,
    "max_branches": 3
  }'
```

### 2. 等待自动合并

系统会自动：
- 创建 3 个分支
- 监控状态
- 在合适时机自动合并

### 3. 查看结果

```bash
curl http://localhost:8000/api/tasks/{task_id}
```

---

## 📝 日志输出

```
[AutoMerge] 触发自动合并: 所有分支已完成（3 个完成，0 个剪枝）
[AutoMerge] 开始合并 3 个分支...
[AutoMerge] 合并完成！
[AutoMerge] 策略: partial
[AutoMerge] 结果: # 性能优化方案...

[AutoMerge] 任务 task_abc123 自动合并完成
```

---

## ⚙️ 配置参数

可以在 `backend_v2.py` 中调整：

```python
auto_merge_service = AutoMergeService(
    db_path="task_branch.db",
    merge_strategy="partial",     # 合并策略
    auto_merge_delay=30,          # 延迟 30 秒
    min_branches=2,               # 至少 2 个分支
    score_threshold=8.0           # 评分阈值 8.0
)
```

---

## 🎉 总结

### ✅ 已实现

- 自动监控任务状态
- 智能判断合并时机
- 后台异步执行
- 多种触发条件
- 完整日志输出
- 手动触发支持

### 🚀 效果

- 无需手动操作
- 智能决策时机
- 节省用户时间
- 保证质量（评分阈值）
- 灵活配置

---

**自动合并功能已完全实现！** 🎊

启动方式：双击 `start_task_branch_system.bat`
访问地址：http://localhost:8000
