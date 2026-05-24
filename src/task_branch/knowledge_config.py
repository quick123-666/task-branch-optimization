"""知识库数据库路径配置（CLI / Web UI 共用）"""

import os
from pathlib import Path

_DEFAULT_KNOWLEDGE_DB = (
    Path.home() / "Desktop" / "kuakegongxxiang" / "askdb" / "data" / "knowledge.db"
)


def get_knowledge_db_path() -> str:
    """返回知识库 SQLite 路径，优先读取环境变量 KNOWLEDGE_DB_PATH。"""
    raw = os.getenv("KNOWLEDGE_DB_PATH", "").strip()
    if raw:
        return str(Path(raw).expanduser())
    return str(_DEFAULT_KNOWLEDGE_DB)
