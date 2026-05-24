# Task Branch Web UI v3

多路分叉任务优化系统的 Web 控制台。

## 启动

```bash
# 推荐方式
python webui/start.py

# Windows
start_webui.bat

# 或直接运行后端
cd webui && python app.py
```

访问 http://localhost:8000

## 界面结构

| 区域 | 功能 |
|------|------|
| 顶栏 | 任务信息、健康状态、合并/新建 |
| 任务侧栏 | 任务列表、搜索 |
| 分支树 | 树形结构、多选合并 |
| 对话区 | 分支独立聊天、评估/分叉 |
| 详情面板 | 分支元数据、评估与合并结果 |

## 文件结构

```
webui/
├── app.py              # 统一后端 API
├── start.py            # 启动脚本
├── static/
│   ├── index.html      # 主界面
│   ├── css/app.css
│   └── js/app.js
└── task_branch.db      # 运行时数据库
```

## API Key

设置环境变量之一：

- `DEEPSEEK_API_KEY`
- `OPENAI_API_KEY`
- `ANTHROPIC_API_KEY`

或设置 `LITELLM_MODEL` 指定模型。

## 旧版文件

`backend_v3.py`、`index_v2.html` 等为旧版，请使用 `app.py` + `index.html`。
