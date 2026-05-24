"""


:
- //
- 
- 

: sqlite3 (), litellm ()
"""

import sqlite3
import json
import time
from typing import List, Dict, Optional, Any
from datetime import datetime


def _parse_tags_field(raw) -> List:
    if not raw:
        return []
    if isinstance(raw, list):
        return raw
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return [str(raw)]

from .models import (
    TaskBranch,
    ContextSnapshot,
    Fact,
    KnowledgeRecord,
    KnowledgeType,
)
from .memory_fts import ensure_episodes_table, ensure_knowledge_fts, fts_enabled, fts_search_knowledge


class ContextManager:
    """"""
    
    def __init__(self, db_path: str):
        """
        
        
        Args:
            db_path: SQLite 
        """
        self.db_path = db_path
        self._init_db()
    
    def _init_db(self):
        """"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        #  branch_knowledge 
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS branch_knowledge (
                id TEXT PRIMARY KEY,
                knowledge_type TEXT NOT NULL,
                content TEXT NOT NULL,
                confidence REAL NOT NULL,
                source_task_id TEXT,
                source_branch_id TEXT,
                tags TEXT,
                embedding TEXT,
                used_count INTEGER DEFAULT 0,
                last_used_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 
        try:
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_type ON branch_knowledge(knowledge_type)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_created ON branch_knowledge(created_at DESC)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_tags ON branch_knowledge(tags)")
        except:
            pass  # 
        
        conn.commit()
        conn.close()

        if fts_enabled():
            conn = sqlite3.connect(self.db_path)
            try:
                ensure_knowledge_fts(conn)
                ensure_episodes_table(conn)
                conn.commit()
            except sqlite3.OperationalError:
                pass
            finally:
                conn.close()
    
    async def create_branch_context(
        self, 
        parent_branch: Optional[TaskBranch],
        sibling_branches: List[TaskBranch]
    ) -> ContextSnapshot:
        """
        
        
        :
        1. 
        2. 
        3. 
        
        Args:
            parent_branch:  None
            sibling_branches: 
            
        Returns:
            ContextSnapshot: 
        """
        context = ContextSnapshot()
        
        # 1. 
        if parent_branch:
            context.inherited["parent_facts"] = parent_branch.context.shared["facts"]
            # 
            context.shared["constraints"] = parent_branch.context.shared["constraints"].copy()
            context.shared["avoid"] = parent_branch.context.shared["avoid"].copy()
        
        # 2. 
        for sibling in sibling_branches:
            insights = await self._extract_insights(sibling)
            context.inherited["sibling_insights"].extend(insights)
        
        # 3. 
        context.shared["avoid"].extend(await self._load_global_avoid_list())
        context.shared["avoid"] = list(set(context.shared["avoid"]))  # 
        
        return context
    
    async def update_shared_context(
        self, 
        branch: TaskBranch,
        new_facts: List[Fact]
    ):
        """
        
        
        :
        1. 
        2. branch_knowledge 
        3. 
        
        Args:
            branch: 
            new_facts: 
        """
        # 1. 
        branch.context.shared["facts"].extend(new_facts)
        
        # 2. 
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        for fact in new_facts:
            # 
            cursor.execute("""
                SELECT id FROM branch_knowledge
                WHERE content = ? AND knowledge_type = 'pattern'
            """, (fact.content,))
            
            if cursor.fetchone() is None:
                # 
                cursor.execute("""
                    INSERT INTO branch_knowledge
                    (id, knowledge_type, content, confidence, source_branch_id, created_at)
                    VALUES (?, 'pattern', ?, ?, ?, ?)
                """, (
                    f"fact_{int(time.time() * 1000)}",  #  ID
                    fact.content,
                    fact.confidence,
                    fact.source_branch_id,
                    datetime.now().isoformat()
                ))
        
        conn.commit()
        conn.close()
        
        # 3. 
        # await self._notify_other_branches(branch, new_facts)
        print(f" :  {len(new_facts)} ")
    
    async def cleanup_context(self, branch: TaskBranch):
        """
        
        
        :
        1. 
        2. 
        3. 
        
        Args:
            branch: 
        """
        # 1. 
        branch.context.private["messages"] = []
        branch.context.private["artifacts"] = []
        print(f" ")
        
        # 2. 
        high_confidence_facts = [
            f for f in branch.context.shared["facts"]
            if f.confidence > 0.8
        ]
        branch.context.shared["facts"] = high_confidence_facts
        print(f" :  {len(high_confidence_facts)} ")
        
        # 3. 
        # 
        print(f" : {len(branch.context.inherited['parent_facts'])} , {len(branch.context.inherited['sibling_insights'])} ")
    
    async def query_knowledge(
        self,
        query: str,
        knowledge_type: Optional[str] = None,
        limit: int = 10
    ) -> List[KnowledgeRecord]:
        """
        
        
        Args:
            query: 
            knowledge_type: 'pattern'  'anti-pattern'
            limit: 
            
        Returns:
            List[KnowledgeRecord]: 
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        rows = []
        if fts_enabled():
            rows = fts_search_knowledge(
                conn, query, knowledge_type=knowledge_type, limit=limit
            )

        if not rows:
            sql = "SELECT * FROM branch_knowledge WHERE content LIKE ?"
            params = [f"%{query}%"]
            if knowledge_type:
                sql += " AND knowledge_type = ?"
                params.append(knowledge_type)
            sql += " ORDER BY confidence DESC, created_at DESC LIMIT ?"
            params.append(limit)
            cursor.execute(sql, params)
            rows = cursor.fetchall()
        
        records = []
        for row in rows:
            records.append(self._row_to_knowledge_record(row))
        
        conn.close()
        
        return records

    def _row_to_knowledge_record(self, row: tuple) -> KnowledgeRecord:
        """兼容含/不含 embedding 列的 branch_knowledge 表结构"""
        if len(row) >= 11:
            tags_raw, embed_raw, used_count, last_used_at, created_at = (
                row[6], row[7], row[8], row[9], row[10]
            )
        else:
            tags_raw, embed_raw, used_count, last_used_at, created_at = (
                row[6], None, row[7], row[8], row[9]
            )

        ktype = row[1]
        try:
            knowledge_type = KnowledgeType(ktype)
        except ValueError:
            knowledge_type = KnowledgeType.PATTERN

        embedding = None
        if embed_raw:
            try:
                embedding = json.loads(embed_raw) if isinstance(embed_raw, str) else embed_raw
            except (json.JSONDecodeError, TypeError):
                embedding = None

        return KnowledgeRecord(
            id=row[0],
            knowledge_type=knowledge_type,
            content=row[2],
            confidence=row[3],
            source_task_id=row[4],
            source_branch_id=row[5],
            tags=_parse_tags_field(tags_raw),
            embedding=embedding,
            used_count=used_count or 0,
            last_used_at=last_used_at,
            created_at=created_at,
        )

    async def save_knowledge_record(
        self,
        content: str,
        knowledge_type: str,
        confidence: float,
        source_task_id: Optional[str] = None,
        source_branch_id: Optional[str] = None,
    ) -> bool:
        """写入 branch_knowledge（pattern / anti-pattern）"""
        content = (content or "").strip()
        if not content:
            return False

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id FROM branch_knowledge
            WHERE content = ? AND knowledge_type = ?
            """,
            (content, knowledge_type),
        )
        if cursor.fetchone():
            conn.close()
            return False

        record_id = f"kn_{int(time.time() * 1000)}"
        cursor.execute(
            """
            INSERT INTO branch_knowledge
            (id, knowledge_type, content, confidence, source_task_id, source_branch_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record_id,
                knowledge_type,
                content,
                confidence,
                source_task_id,
                source_branch_id,
                datetime.now().isoformat(),
            ),
        )
        conn.commit()
        conn.close()
        return True

    async def load_global_avoid_list(self) -> List[str]:
        """全局反模式列表（供跨分支共享）"""
        return await self._load_global_avoid_list()
    
    async def _extract_insights(self, branch: TaskBranch) -> List[str]:
        """
        
        
        :
        1.  artifacts  important 
        2. 
        
        Args:
            branch: 
            
        Returns:
            List[str]: 
        """
        insights = []
        
        # 1.  artifacts 
        for artifact in branch.context.private.get("artifacts", []):
            if artifact.get("important", False):
                insights.append(artifact.get("content", ""))
        
        # 2. 
        for eval in branch.evaluation_history:
            if eval.score >= 8.0:  # >= 8.0
                insights.append(f": {eval.reasoning}")
        
        return insights
    
    async def _load_global_avoid_list(self) -> List[str]:
        """
        
        
         branch_knowledge  knowledge_type='anti-pattern' 
        
        Returns:
            List[str]: 
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT content FROM branch_knowledge
            WHERE knowledge_type = 'anti-pattern'
            ORDER BY confidence DESC
            LIMIT 20
        """)
        
        avoid_list = [row[0] for row in cursor.fetchall()]
        conn.close()
        
        return avoid_list
    
    async def _notify_other_branches(
        self, 
        branch: TaskBranch,
        new_facts: List[Fact]
    ):
        """
        
        
        
        :
        1. Redis Pub/Sub
        2. WebSocket 
        3. 
        
        Args:
            branch: 
            new_facts: 
        """
        # TODO: 
        pass
    
    def export_context(self, branch: TaskBranch) -> str:
        """
        
        
        Args:
            branch: 
            
        Returns:
            str: JSON 
        """
        context_dict = {
            "branch_id": branch.id,
            "private": branch.context.private,
            "shared": {
                "facts_count": len(branch.context.shared["facts"]),
                "constraints": branch.context.shared["constraints"],
                "avoid": branch.context.shared["avoid"]
            },
            "inherited": {
                "parent_facts_count": len(branch.context.inherited["parent_facts"]),
                "sibling_insights_count": len(branch.context.inherited["sibling_insights"])
            }
        }
        
        return json.dumps(context_dict, ensure_ascii=False, indent=2)
