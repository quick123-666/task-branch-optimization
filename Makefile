# Task Branch Optimization v2.0
# Makefile - 自动化任务

.PHONY: help install test lint format clean docker-build docker-run

# 默认目标
help:
	@echo "Task Branch Optimization v2.0 - 可用命令:"
	@echo ""
	@echo "  make install        安装依赖"
	@echo "  make install-dev    安装开发依赖"
	@echo "  make test           运行测试"
	@echo "  make test-cov       运行测试（带覆盖率）"
	@echo "  make lint           代码检查（flake8 + mypy）"
	@echo "  make format         代码格式化（black）"
	@echo "  make clean          清理临时文件"
	@echo "  make docker-build   构建 Docker 镜像"
	@echo "  make docker-run     运行 Docker 容器"
	@echo "  make db-init        初始化数据库"
	@echo "  make db-clean       清理数据库"
	@echo ""

# 安装依赖
install:
	pip install -r requirements.txt

# 安装开发依赖
install-dev:
	pip install -r requirements.txt
	pip install pytest pytest-asyncio pytest-cov black flake8 mypy

# 运行测试
test:
	pytest tests/ -v

# 运行测试（带覆盖率）
test-cov:
	pytest tests/ --cov=src --cov-report=html --cov-report=term

# 代码检查
lint:
	flake8 src/ tests/ --max-line-length=100 --exclude=__pycache__
	mypy src/ --ignore-missing-imports

# 代码格式化
format:
	black src/ tests/ --line-length=100

# 清理临时文件
clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	rm -rf htmlcov/ .coverage coverage.xml

# 构建 Docker 镜像
docker-build:
	docker build -t task-branch-optimization:latest .

# 运行 Docker 容器
docker-run:
	docker-compose up -d

# 初始化数据库
db-init:
	python -c "from src.task_branch.context_manager import ContextManager; ContextManager('task_branch.db')"

# 清理数据库
db-clean:
	rm -f task_branch.db task_branch.db-journal task_branch.db-wal

# 运行演示
demo:
	python examples/demo_task.py

webui:
	cd webui && python start.py
