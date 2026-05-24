"""跨分支知识检索与沉淀（任务库 + askdb 外部库）"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .context_manager import ContextManager
from .knowledge_config import get_knowledge_db_path
from .memory_fts import ensure_episodes_table, fts_enabled, fts_search_episodes
from .models import Fact, TaskBranch
from .storage import TaskStorage


def _parse_tags(raw) -> List[str]:
    if not raw:
        return []
    if isinstance(raw, list):
        return raw
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return [str(raw)]


class KnowledgeService:
    """统一知识层：检索复用 + 跨分支写入"""

    def __init__(self, task_db_path: str, external_db_path: Optional[str] = None):
        self.task_db_path = task_db_path
        self.context_manager = ContextManager(task_db_path)
        self.external_db_path = external_db_path or get_knowledge_db_path()
        self._external_query = None

    def _get_external_query(self):
        if self._external_query is None and Path(self.external_db_path).exists():
            from tools.knowledge_query import KnowledgeQuery

            self._external_query = KnowledgeQuery(db_path=self.external_db_path)
        return self._external_query

    async def search_for_prompt(
        self,
        query: str,
        task_id: Optional[str] = None,
        limit: int = 8,
    ) -> Dict[str, Any]:
        """为对话 system prompt 聚合知识（任务库 + askdb + 全局反模式）"""
        patterns = await self.context_manager.query_knowledge(
            query, knowledge_type="pattern", limit=max(2, limit // 2)
        )
        anti_patterns = await self.context_manager.query_knowledge(
            query, knowledge_type="anti-pattern", limit=max(2, limit // 3)
        )
        avoid_list = await self.context_manager.load_global_avoid_list()

        external: List[Dict[str, Any]] = []
        tool = self._get_external_query()
        if tool:
            try:
                external = tool.keyword_search(query, limit=max(3, limit // 2))
            except Exception:
                external = []

        episodes = self.search_episodes(query, task_id=task_id, limit=max(3, limit // 2))

        return {
            "patterns": [r.content for r in patterns],
            "anti_patterns": [r.content for r in anti_patterns],
            "avoid": avoid_list[:10],
            "external": [r.get("content", "") for r in external if r.get("content")],
            "episodes": [e.get("summary", "") for e in episodes if e.get("summary")],
            "task_id": task_id,
            "query": query,
        }

    def search_episodes(
        self,
        query: str,
        *,
        task_id: Optional[str] = None,
        branch_id: Optional[str] = None,
        limit: int = 8,
    ) -> List[Dict[str, Any]]:
        if not fts_enabled():
            return []
        conn = sqlite3.connect(self.task_db_path)
        try:
            ensure_episodes_table(conn)
            conn.commit()
            hits = fts_search_episodes(conn, query, branch_id=branch_id, limit=limit)
            if task_id:
                hits = [h for h in hits if h.get("task_id") == task_id or not h.get("task_id")]
            return hits
        except sqlite3.OperationalError:
            return []
        finally:
            conn.close()

    def save_episode(
        self,
        *,
        branch_id: str,
        task_id: str,
        user_message: str,
        assistant_message: str,
        confidence: float = 0.55,
    ) -> None:
        summary = assistant_message.strip().replace("\n", " ")[:400]
        if len(summary) < 40:
            return
        conn = sqlite3.connect(self.task_db_path)
        try:
            ensure_episodes_table(conn)
            conn.execute(
                """
                INSERT INTO branch_episodes
                (id, task_id, branch_id, user_message, assistant_message, summary, confidence, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"ep_{int(time.time() * 1000)}",
                    task_id,
                    branch_id,
                    user_message[:500],
                    assistant_message[:2000],
                    summary,
                    confidence,
                    time.time(),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def get_sibling_insights(
        self,
        storage: TaskStorage,
        branch: TaskBranch,
        max_siblings: int = 5,
    ) -> List[str]:
        """同任务兄弟分支的评分与近期结论（跨分支共享）"""
        branches = storage.get_task_branches(branch.task_id)
        siblings = [
            b
            for b in branches
            if b.id != branch.id
            and b.parent_branch_id == branch.parent_branch_id
        ][:max_siblings]

        insights: List[str] = []
        for sib in siblings:
            label = sib.task_description or sib.id[:8]
            if sib.evaluation_score is not None:
                insights.append(f"[{label}] 评分 {sib.evaluation_score:.1f}/10")
            own_chat = storage.get_chat_history(sib.id)
            for msg in reversed(own_chat):
                if msg.get("role") == "assistant" and msg.get("content"):
                    snippet = msg["content"].strip().replace("\n", " ")[:180]
                    insights.append(f"[{label}] 近期结论: {snippet}")
                    break
        return insights

    def format_knowledge_block(
        self,
        knowledge: Dict[str, Any],
        sibling_insights: Optional[List[str]] = None,
    ) -> str:
        """格式化为可注入 system prompt 的文本块"""
        sections: List[str] = []

        if sibling_insights:
            sections.append("## 兄弟分支洞察（跨分支共享）")
            for item in sibling_insights[:6]:
                sections.append(f"- {item}")

        if knowledge.get("patterns"):
            sections.append("## 相关成功模式")
            for item in knowledge["patterns"][:5]:
                sections.append(f"- {item}")

        if knowledge.get("anti_patterns") or knowledge.get("avoid"):
            sections.append("## 需避免的做法")
            for item in (knowledge.get("anti_patterns") or [])[:4]:
                sections.append(f"- {item}")
            for item in (knowledge.get("avoid") or [])[:4]:
                if item not in (knowledge.get("anti_patterns") or []):
                    sections.append(f"- {item}")

        if knowledge.get("external"):
            sections.append("## 外部知识库 (askdb)")
            for item in knowledge["external"][:4]:
                sections.append(f"- {item}")

        if knowledge.get("episodes"):
            sections.append("## 情景记忆（近期对话片段）")
            for item in knowledge["episodes"][:4]:
                sections.append(f"- {item}")

        if not sections:
            return ""
        return "\n".join(sections)

    async def save_knowledge(
        self,
        content: str,
        knowledge_type: str,
        confidence: float,
        source_task_id: Optional[str] = None,
        source_branch_id: Optional[str] = None,
    ) -> bool:
        return await self.context_manager.save_knowledge_record(
            content=content,
            knowledge_type=knowledge_type,
            confidence=confidence,
            source_task_id=source_task_id,
            source_branch_id=source_branch_id,
        )

    async def record_evaluation_insights(
        self,
        branch: TaskBranch,
        task_id: str,
        score: float,
        reasoning: str,
        should_stop: bool,
    ) -> None:
        """评估后沉淀 pattern / anti-pattern"""
        label = branch.task_description or branch.id[:8]
        if score >= 7.0 and reasoning.strip():
            fact = Fact(
                content=f"[{label}] {reasoning.strip()}",
                confidence=min(score / 10.0, 1.0),
                source_branch_id=branch.id,
            )
            await self.context_manager.update_shared_context(branch, [fact])
            await self.save_knowledge(
                content=fact.content,
                knowledge_type="pattern",
                confidence=fact.confidence,
                source_task_id=task_id,
                source_branch_id=branch.id,
            )
        elif should_stop or score < 4.0:
            content = f"[{label}] {reasoning.strip() or '低质量分支，应避免类似方案'}"
            await self.save_knowledge(
                content=content,
                knowledge_type="anti-pattern",
                confidence=max(0.5, (10.0 - score) / 10.0),
                source_task_id=task_id,
                source_branch_id=branch.id,
            )

    async def record_chat_insight(
        self,
        branch: TaskBranch,
        task_id: str,
        user_message: str,
        assistant_message: str,
    ) -> None:
        """对话后提取简短可复用结论写入知识库"""
        if len(assistant_message.strip()) < 80:
            return
        label = branch.task_description or branch.id[:8]
        snippet = assistant_message.strip().replace("\n", " ")[:320]
        content = f"[{label}] 针对「{user_message[:60]}」: {snippet}"
        await self.save_knowledge(
            content=content,
            knowledge_type="pattern",
            confidence=0.55,
            source_task_id=task_id,
            source_branch_id=branch.id,
        )
        self.save_episode(
            branch_id=branch.id,
            task_id=task_id,
            user_message=user_message,
            assistant_message=assistant_message,
        )
