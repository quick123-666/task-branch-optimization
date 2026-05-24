"""SQLite FTS5 辅助：branch_knowledge / branch_episodes 全文检索"""

from __future__ import annotations

import re
import sqlite3
from typing import Any, Dict, List, Optional, Tuple


def fts_enabled() -> bool:
    try:
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE VIRTUAL TABLE t USING fts5(content)")
        conn.close()
        return True
    except sqlite3.OperationalError:
        return False


def sanitize_fts_query(query: str) -> str:
    """将用户输入转为 FTS5 MATCH 安全片段"""
    q = (query or "").strip()
    if not q:
        return ""
    q = re.sub(r'[^\w\u4e00-\u9fff\s\-"]+', " ", q)
    tokens = [t for t in q.split() if t]
    if not tokens:
        return ""
    # 前缀匹配提高召回
    return " OR ".join(f'"{t}"*' for t in tokens[:12])


def ensure_knowledge_fts(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS branch_knowledge_fts USING fts5(
            content,
            knowledge_type,
            content='branch_knowledge',
            content_rowid='rowid'
        )
        """
    )
    for sql in (
        """
        CREATE TRIGGER IF NOT EXISTS branch_knowledge_fts_ai AFTER INSERT ON branch_knowledge BEGIN
            INSERT INTO branch_knowledge_fts(rowid, content, knowledge_type)
            VALUES (new.rowid, new.content, new.knowledge_type);
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS branch_knowledge_fts_ad AFTER DELETE ON branch_knowledge BEGIN
            INSERT INTO branch_knowledge_fts(branch_knowledge_fts, rowid, content, knowledge_type)
            VALUES ('delete', old.rowid, old.content, old.knowledge_type);
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS branch_knowledge_fts_au AFTER UPDATE ON branch_knowledge BEGIN
            INSERT INTO branch_knowledge_fts(branch_knowledge_fts, rowid, content, knowledge_type)
            VALUES ('delete', old.rowid, old.content, old.knowledge_type);
            INSERT INTO branch_knowledge_fts(rowid, content, knowledge_type)
            VALUES (new.rowid, new.content, new.knowledge_type);
        END
        """,
    ):
        conn.execute(sql)
    # 回填已有数据
    conn.execute(
        """
        INSERT INTO branch_knowledge_fts(rowid, content, knowledge_type)
        SELECT rowid, content, knowledge_type FROM branch_knowledge
        WHERE rowid NOT IN (SELECT rowid FROM branch_knowledge_fts)
        """
    )


def ensure_episodes_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS branch_episodes (
            id TEXT PRIMARY KEY,
            task_id TEXT,
            branch_id TEXT NOT NULL,
            user_message TEXT,
            assistant_message TEXT,
            summary TEXT NOT NULL,
            confidence REAL DEFAULT 0.5,
            created_at REAL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_episodes_branch ON branch_episodes(branch_id)"
    )
    conn.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS branch_episodes_fts USING fts5(
            summary,
            user_message,
            assistant_message,
            content='branch_episodes',
            content_rowid='rowid'
        )
        """
    )
    for sql in (
        """
        CREATE TRIGGER IF NOT EXISTS branch_episodes_fts_ai AFTER INSERT ON branch_episodes BEGIN
            INSERT INTO branch_episodes_fts(rowid, summary, user_message, assistant_message)
            VALUES (new.rowid, new.summary, new.user_message, new.assistant_message);
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS branch_episodes_fts_ad AFTER DELETE ON branch_episodes BEGIN
            INSERT INTO branch_episodes_fts(branch_episodes_fts, rowid, summary, user_message, assistant_message)
            VALUES ('delete', old.rowid, old.summary, old.user_message, old.assistant_message);
        END
        """,
        """
        CREATE TRIGGER IF NOT EXISTS branch_episodes_fts_au AFTER UPDATE ON branch_episodes BEGIN
            INSERT INTO branch_episodes_fts(branch_episodes_fts, rowid, summary, user_message, assistant_message)
            VALUES ('delete', old.rowid, old.summary, old.user_message, old.assistant_message);
            INSERT INTO branch_episodes_fts(rowid, summary, user_message, assistant_message)
            VALUES (new.rowid, new.summary, new.user_message, new.assistant_message);
        END
        """,
    ):
        conn.execute(sql)


def fts_search_knowledge(
    conn: sqlite3.Connection,
    query: str,
    *,
    knowledge_type: Optional[str] = None,
    limit: int = 10,
) -> List[Tuple[Any, ...]]:
    match = sanitize_fts_query(query)
    if not match:
        return []
    sql = """
        SELECT k.* FROM branch_knowledge k
        JOIN branch_knowledge_fts f ON k.rowid = f.rowid
        WHERE branch_knowledge_fts MATCH ?
    """
    params: List[Any] = [match]
    if knowledge_type:
        sql += " AND k.knowledge_type = ?"
        params.append(knowledge_type)
    sql += " ORDER BY bm25(branch_knowledge_fts) LIMIT ?"
    params.append(limit)
    try:
        return conn.execute(sql, params).fetchall()
    except sqlite3.OperationalError:
        return []


def fts_search_episodes(
    conn: sqlite3.Connection,
    query: str,
    *,
    branch_id: Optional[str] = None,
    limit: int = 8,
) -> List[Dict[str, Any]]:
    match = sanitize_fts_query(query)
    if not match:
        return []
    sql = """
        SELECT e.id, e.task_id, e.branch_id, e.summary, e.confidence, e.created_at
        FROM branch_episodes e
        JOIN branch_episodes_fts f ON e.rowid = f.rowid
        WHERE branch_episodes_fts MATCH ?
    """
    params: List[Any] = [match]
    if branch_id:
        sql += " AND e.branch_id = ?"
        params.append(branch_id)
    sql += " ORDER BY bm25(branch_episodes_fts) LIMIT ?"
    params.append(limit)
    try:
        rows = conn.execute(sql, params).fetchall()
    except sqlite3.OperationalError:
        return []
    return [
        {
            "id": r[0],
            "task_id": r[1],
            "branch_id": r[2],
            "summary": r[3],
            "confidence": r[4],
            "created_at": r[5],
            "layer": "episodic",
        }
        for r in rows
    ]
