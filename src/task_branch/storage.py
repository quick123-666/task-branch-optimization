"""
Task Branch Optimization v2.0 - 核心模块适配层
提供简化的接口，方便后端调用
"""

import sqlite3
import json
import time
from typing import List, Dict, Optional, Any
from datetime import datetime
from pathlib import Path

from .models import (
    Task,
    TaskBranch,
    TaskStatus,
    BranchStatus,
    EvaluationResult,
    ContextSnapshot,
    generate_id
)


class TaskStorage:
    """任务存储管理器 - 简化版"""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._init_db()
    
    def _init_db(self):
        """初始化数据库"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 任务表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                description TEXT NOT NULL,
                task_type TEXT DEFAULT 'general',
                status TEXT DEFAULT 'pending',
                main_branch_id TEXT,
                created_at REAL,
                updated_at REAL
            )
        """)
        
        # 分支表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS branches (
                id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                parent_branch_id TEXT,
                depth INTEGER DEFAULT 0,
                status TEXT DEFAULT 'active',
                task_description TEXT,
                evaluation_score REAL,
                cost REAL DEFAULT 0,
                created_at REAL,
                updated_at REAL,
                FOREIGN KEY (task_id) REFERENCES tasks(id)
            )
        """)
        
        # 聊天历史表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS chat_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                branch_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                timestamp REAL,
                FOREIGN KEY (branch_id) REFERENCES branches(id)
            )
        """)
        
        conn.commit()
        conn.close()
        self._migrate_schema()

    def _migrate_schema(self):
        """增量迁移：策略分支相关列"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        migrations = [
            ("branches", "strategy_profile_id", "TEXT"),
            ("tasks", "tournament_mode", "INTEGER DEFAULT 0"),
            ("tasks", "winning_strategy_id", "TEXT"),
            ("tasks", "winning_branch_id", "TEXT"),
        ]
        for table, column, col_type in migrations:
            try:
                cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")
            except sqlite3.OperationalError:
                pass
        conn.commit()
        conn.close()

    def _branch_from_row(self, row) -> TaskBranch:
        branch = TaskBranch(
            id=row[0],
            task_id=row[1],
            parent_branch_id=row[2],
            depth=row[3],
            status=BranchStatus(row[4]),
            task_description=row[5],
            context=ContextSnapshot(),
        )
        branch.evaluation_score = row[6]
        branch.cost = (row[7] or 0) if len(row) > 7 else 0
        branch.created_at = row[8] if len(row) > 8 else None
        branch.strategy_profile_id = row[10] if len(row) > 10 else None
        return branch

    def _task_from_row(self, row) -> Task:
        task = Task(
            id=row[0],
            description=row[1],
            task_type=row[2],
            status=TaskStatus(row[3]),
            main_branch_id=row[4],
            created_at=row[5],
        )
        task.tournament_mode = bool(row[7]) if len(row) > 7 and row[7] else False
        task.winning_strategy_id = row[8] if len(row) > 8 else None
        task.winning_branch_id = row[9] if len(row) > 9 else None
        return task
    
    def create_task(
        self,
        description: str,
        task_type: str = "general",
        main_branch_id: Optional[str] = None
    ) -> Task:
        """创建任务"""
        task_id = generate_id("task")
        now = time.time()
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO tasks (id, description, task_type, status, main_branch_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (task_id, description, task_type, "pending", main_branch_id, now, now))
        
        conn.commit()
        conn.close()
        
        return Task(
            id=task_id,
            description=description,
            task_type=task_type,
            status=TaskStatus.PENDING,
            main_branch_id=main_branch_id
        )
    
    def get_task(self, task_id: str) -> Optional[Task]:
        """获取任务"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM tasks WHERE id = ?", (task_id,))
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return None
        
        return self._task_from_row(row)
    
    def get_all_tasks(self) -> List[Task]:
        """获取所有任务"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM tasks ORDER BY created_at DESC")
        rows = cursor.fetchall()
        conn.close()
        
        return self._rows_to_tasks(rows)

    def search_tasks(self, query: str, limit: int = 50) -> List[Task]:
        """按描述、类型或 ID 模糊搜索任务"""
        pattern = f"%{query.strip()}%"
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM tasks
            WHERE description LIKE ? OR task_type LIKE ? OR id LIKE ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (pattern, pattern, pattern, limit),
        )
        rows = cursor.fetchall()
        conn.close()
        return self._rows_to_tasks(rows)

    def _rows_to_tasks(self, rows) -> List[Task]:
        return [self._task_from_row(row) for row in rows]

    def set_task_tournament(
        self,
        task_id: str,
        enabled: bool = True,
        winning_strategy_id: Optional[str] = None,
        winning_branch_id: Optional[str] = None,
    ) -> None:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE tasks
            SET tournament_mode = ?, winning_strategy_id = ?, winning_branch_id = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                1 if enabled else 0,
                winning_strategy_id,
                winning_branch_id,
                time.time(),
                task_id,
            ),
        )
        conn.commit()
        conn.close()

    def set_tournament_winner(
        self,
        task_id: str,
        strategy_id: str,
        branch_id: str,
    ) -> None:
        self.set_task_tournament(
            task_id,
            enabled=True,
            winning_strategy_id=strategy_id,
            winning_branch_id=branch_id,
        )
    
    def update_task_status(self, task_id: str, status: TaskStatus):
        """更新任务状态"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute(
            "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
            (status.value, time.time(), task_id)
        )
        
        conn.commit()
        conn.close()

    def update_task_main_branch(self, task_id: str, main_branch_id: str):
        """更新任务的主分支 ID"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute(
            "UPDATE tasks SET main_branch_id = ?, updated_at = ? WHERE id = ?",
            (main_branch_id, time.time(), task_id)
        )

        conn.commit()
        conn.close()

    def delete_task(self, task_id: str) -> bool:
        """删除任务及其分支和聊天记录"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("SELECT id FROM branches WHERE task_id = ?", (task_id,))
        branch_ids = [row[0] for row in cursor.fetchall()]

        for branch_id in branch_ids:
            cursor.execute("DELETE FROM chat_history WHERE branch_id = ?", (branch_id,))

        cursor.execute("DELETE FROM branches WHERE task_id = ?", (task_id,))
        cursor.execute("DELETE FROM tasks WHERE id = ?", (task_id,))

        deleted = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return deleted
    
    # ==================== 分支操作 ====================
    
    def create_branch(
        self,
        task_id: str,
        parent_branch_id: Optional[str],
        depth: int,
        task_description: str,
        strategy_profile_id: Optional[str] = None,
    ) -> TaskBranch:
        """创建分支"""
        branch_id = generate_id("branch")
        now = time.time()
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO branches (
                id, task_id, parent_branch_id, depth, status,
                task_description, created_at, updated_at, strategy_profile_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            branch_id, task_id, parent_branch_id, depth, "active",
            task_description, now, now, strategy_profile_id,
        ))
        
        conn.commit()
        conn.close()
        
        branch = TaskBranch(
            id=branch_id,
            task_id=task_id,
            parent_branch_id=parent_branch_id,
            depth=depth,
            status=BranchStatus.ACTIVE,
            task_description=task_description,
            context=ContextSnapshot(),
        )
        branch.strategy_profile_id = strategy_profile_id
        return branch
    
    def get_branch(self, branch_id: str) -> Optional[TaskBranch]:
        """获取分支"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM branches WHERE id = ?", (branch_id,))
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return None
        
        return self._branch_from_row(row)
    
    def get_task_branches(self, task_id: str) -> List[TaskBranch]:
        """获取任务的所有分支"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute(
            "SELECT * FROM branches WHERE task_id = ? ORDER BY depth, created_at",
            (task_id,)
        )
        rows = cursor.fetchall()
        conn.close()
        
        branches = []
        for row in rows:
            branches.append(self._branch_from_row(row))
        return branches

    def _collect_branch_subtree_ids(self, branch_id: str, cursor) -> List[str]:
        ids = [branch_id]
        cursor.execute("SELECT id FROM branches WHERE parent_branch_id = ?", (branch_id,))
        for (child_id,) in cursor.fetchall():
            ids.extend(self._collect_branch_subtree_ids(child_id, cursor))
        return ids

    def delete_branch(self, branch_id: str) -> bool:
        """删除分支及其所有子分支和聊天记录"""
        branch = self.get_branch(branch_id)
        if not branch:
            return False

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        subtree_ids = self._collect_branch_subtree_ids(branch_id, cursor)

        for bid in subtree_ids:
            cursor.execute("DELETE FROM chat_history WHERE branch_id = ?", (bid,))
        for bid in subtree_ids:
            cursor.execute("DELETE FROM branches WHERE id = ?", (bid,))

        conn.commit()
        conn.close()
        return True
    
    def update_branch_status(self, branch_id: str, status: BranchStatus):
        """更新分支状态"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute(
            "UPDATE branches SET status = ?, updated_at = ? WHERE id = ?",
            (status.value, time.time(), branch_id)
        )
        
        conn.commit()
        conn.close()
    
    def update_branch_evaluation(self, branch_id: str, score: float):
        """更新分支评分"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute(
            "UPDATE branches SET evaluation_score = ?, updated_at = ? WHERE id = ?",
            (score, time.time(), branch_id)
        )
        
        conn.commit()
        conn.close()
    
    # ==================== 聊天历史操作 ====================
    
    def get_chat_history(self, branch_id: str) -> List[Dict]:
        """获取当前分支自身的聊天历史（不含祖先）"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute(
            "SELECT role, content, timestamp FROM chat_history WHERE branch_id = ? ORDER BY timestamp",
            (branch_id,)
        )
        rows = cursor.fetchall()
        conn.close()
        
        return [
            {
                "role": row[0],
                "content": row[1],
                "timestamp": row[2]
            }
            for row in rows
        ]

    def get_branch_ancestry(self, branch_id: str) -> List[str]:
        """从根分支到当前分支的 ID 链（含当前分支）"""
        chain: List[str] = []
        current_id: Optional[str] = branch_id
        seen: set = set()

        while current_id and current_id not in seen:
            seen.add(current_id)
            chain.append(current_id)
            branch = self.get_branch(current_id)
            if not branch or not branch.parent_branch_id:
                break
            current_id = branch.parent_branch_id

        chain.reverse()
        return chain

    def get_own_message_counts(self, task_id: str) -> Dict[str, int]:
        """各分支自身消息数（不含继承）"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT ch.branch_id, COUNT(*) FROM chat_history ch
            JOIN branches b ON b.id = ch.branch_id
            WHERE b.task_id = ?
            GROUP BY ch.branch_id
            """,
            (task_id,),
        )
        rows = cursor.fetchall()
        conn.close()
        return {row[0]: row[1] for row in rows}

    def get_effective_chat_history(self, branch_id: str) -> List[Dict]:
        """
        获取有效聊天历史：沿父链只读引用，不复制数据（类似 git 继承）。
        新消息仍只写入当前分支。
        """
        messages: List[Dict] = []
        for source_id in self.get_branch_ancestry(branch_id):
            inherited = source_id != branch_id
            for msg in self.get_chat_history(source_id):
                messages.append({
                    **msg,
                    "source_branch_id": source_id,
                    "inherited": inherited,
                })
        return messages
    
    def add_chat_message(
        self,
        branch_id: str,
        role: str,
        content: str,
        timestamp: Optional[float] = None
    ):
        """添加聊天消息"""
        if timestamp is None:
            timestamp = time.time()
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute(
            "INSERT INTO chat_history (branch_id, role, content, timestamp) VALUES (?, ?, ?, ?)",
            (branch_id, role, content, timestamp)
        )
        
        conn.commit()
        conn.close()
    
    def clear_chat_history(self, branch_id: str):
        """清空聊天历史"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("DELETE FROM chat_history WHERE branch_id = ?", (branch_id,))
        
        conn.commit()
        conn.close()
