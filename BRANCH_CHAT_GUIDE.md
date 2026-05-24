# Task Branch Optimization v2.0 - 独立分支聊天功能

## ✅ 新功能：每个分支独立对话

---

## 🎯 功能概述

每个分支现在都有**独立的聊天上下文**，可以：

- 与不同分支进行独立对话
- 每个分支维护自己的对话历史
- 分支间互不干扰

---

## 🎨 界面布局

```
┌─────────────┬──────────────┬────────────────────┐
│  任务列表   │   分支列表   │     聊天区域       │
│             │              │                    │
│  任务1      │  🌳 主分支   │  [对话消息]        │
│  任务2      │  🌿 分支1    │  [对话消息]        │
│  任务3      │  🌿 分支2    │                    │
│             │              │  [输入框]          │
└─────────────┴──────────────┴────────────────────┘
```

---

## 📊 三栏布局

### 左栏：任务列表

- 显示所有任务
- 点击任务查看分支
- 新建任务按钮

### 中栏：分支列表

- 显示当前任务的所有分支
- 主分支（🌳）在最上面
- 子分支（🌿）在下面
- 点击分支开始对话

### 右栏：聊天区域

- 独立的聊天历史
- 消息输入框
- 操作按钮（评估/分叉/合并）

---

## 🔄 工作流程

### 1. 创建任务

```
点击"+ 新建任务"
    ↓
输入任务描述
    ↓
选择任务类型
    ↓
设置分支数量
    ↓
系统自动创建主分支 + 子分支
```

### 2. 选择分支对话

```
点击任务
    ↓
选择分支
    ↓
在右侧聊天区域输入消息
    ↓
每个分支独立响应
```

---

## 💾 数据存储

### 后端存储

```python
# 分支聊天历史
branch_chats: Dict[str, List[Dict]] = {
    "branch_abc123": [
        {
            "role": "user",
            "content": "用户消息",
            "timestamp": "2026-05-23T12:00:00"
        },
        {
            "role": "assistant",
            "content": "助手回复",
            "timestamp": "2026-05-23T12:00:01"
        }
    ]
}
```

---

## 🔌 API 端点

### GET /api/branches/{branch_id}/chat

获取分支的聊天历史

**响应**:
```json
{
    "branch_id": "branch_abc123",
    "messages": [
        {
            "role": "user",
            "content": "用户消息",
            "timestamp": "2026-05-23T12:00:00"
        }
    ]
}
```

### POST /api/branches/{branch_id}/chat

发送消息到分支

**请求**:
```json
{
    "task_id": "task_xyz",
    "branch_id": "branch_abc123",
    "message": "用户消息内容"
}
```

**响应**:
```json
{
    "branch_id": "branch_abc123",
    "message": {
        "role": "assistant",
        "content": "助手回复内容",
        "timestamp": "2026-05-23T12:00:01"
    }
}
```

---

## 🎯 使用场景

### 场景1：多策略并行探索

```
任务：优化代码性能

🌳 主分支：原始代码
  └─ 🌿 分支1：算法优化
  └─ 🌿 分支2：数据结构优化
  └─ 🌿 分支3：缓存优化

每个分支独立对话，探索不同优化策略
```

### 场景2：A/B 测试

```
任务：设计用户界面

🌳 主分支：需求分析
  └─ 🌿 分支1：方案A - 简洁风格
  └─ 🌿 分支2：方案B - 功能丰富

与每个分支讨论不同的设计方案
```

### 场景3：多角色协作

```
任务：撰写技术文档

🌳 主分支：大纲
  └─ 🌿 分支1：前端视角
  └─ 🌿 分支2：后端视角
  └─ 🌿 分支3：测试视角

每个分支从不同角度撰写内容
```

---

## 🎨 界面特点

### 消息气泡

```
用户消息（右侧，紫色）：
┌────────────────────┐
│  用户消息内容       │
│  12:00            │
└────────────────────┘

助手消息（左侧，灰色）：
┌────────────────────┐
│  助手回复内容       │
│  12:01            │
└────────────────────┘
```

### 分支状态标签

| 状态 | 颜色 | 说明 |
|------|------|------|
| active | 蓝色 | 活跃中，可对话 |
| completed | 绿色 | 已完成 |
| merged | 紫色 | 已合并 |

---

## 📝 操作按钮

每个分支的聊天区域顶部有：

| 按钮 | 功能 |
|------|------|
| **评估** | 评估分支产出质量 |
| **分叉** | 创建子分支 |
| **合并** | 合并到主分支 |

---

## 🚀 快捷键

- **Enter**: 发送消息
- **Shift + Enter**: 换行

---

## 📁 文件结构

```
webui/
├── backend_v2.py          # 后端 API（新增聊天接口）
├── static/
│   ├── index_v3.html      # 新界面：独立分支聊天 ⭐
│   ├── index_v2.html      # 旧界面：分支管理
│   └── index.html         # 旧界面：任务列表
```

---

## 🔧 配置

### 切换界面版本

```python
# backend_v2.py

# 使用新界面（独立分支聊天）
return FileResponse(str(static_dir / "index_v3.html"))

# 使用旧界面（分支管理）
return FileResponse(str(static_dir / "index_v2.html"))
```

---

## 🎯 下一步优化

### 待实现功能

1. **LLM 集成**: 当前是模拟回复，需要接入真实 LLM
2. **上下文继承**: 子分支可以继承父分支的聊天历史
3. **消息导出**: 导出分支的对话记录
4. **分支对比**: 并排对比不同分支的对话

### LLM 集成示例

```python
# backend_v2.py

import litellm

@app.post("/api/branches/{branch_id}/chat")
async def send_branch_message(branch_id: str, request: SendChatRequest):
    # ... 获取聊天历史
    
    # 调用 LLM
    response = await litellm.acompletion(
        model="deepseek/deepseek-chat",
        messages=[
            {"role": "system", "content": "你是任务分支的助手..."},
            *branch_chats[branch_id]  # 历史消息
        ]
    )
    
    # 保存回复
    assistant_msg = {
        "role": "assistant",
        "content": response.choices[0].message.content,
        "timestamp": datetime.now().isoformat()
    }
    branch_chats[branch_id].append(assistant_msg)
    
    return {"branch_id": branch_id, "message": assistant_msg}
```

---

## 🎉 总结

### ✅ 已实现

- 每个分支独立聊天上下文
- 三栏布局界面
- 聊天历史持久化
- 消息发送/接收
- 分支状态显示

### 🚀 效果

- 分支间完全独立
- 对话历史清晰
- 操作流程直观
- 多策略并行探索

---

**独立分支聊天功能已实现！** 🎊

访问地址：http://localhost:8000

**刷新浏览器即可看到新界面！**
