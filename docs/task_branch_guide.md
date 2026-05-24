# Task Branch Optimization - 使用指南

## 快速开始

```bash
pip install -r requirements.txt
python src/main.py init
python src/main.py demo
python webui/start.py
```

## Web UI

访问 http://localhost:8000 ，支持任务创建、分支对话、评估与合并。

## CLI 命令

| 命令 | 说明 |
|------|------|
| `python src/main.py init` | 初始化数据库 |
| `python src/main.py demo` | 运行示例任务 |
| `python webui/start.py` | 启动 Web 控制台 |

## API Key

在 `.env` 或环境变量中配置：

- `DEEPSEEK_API_KEY`
- `OPENAI_API_KEY`
- `ANTHROPIC_API_KEY`
- `LITELLM_MODEL`（可选，覆盖默认模型）

## Docker

```bash
docker-compose up --build
```
