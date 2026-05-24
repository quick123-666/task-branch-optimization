"""
知识查询工具

功能:
- 关键词搜索 (branch_knowledge 表)
- 语义搜索 (可选, 需要 OpenAI embedding API)
- 返回格式化的查询结果

依赖: sqlite3 (内置), openai (可选, 用于 embedding)
"""

import sqlite3
import json
import re
import sys
from pathlib import Path
from typing import List, Dict, Optional, Any
from datetime import datetime


class KnowledgeQuery:
    """知识查询工具"""
    
    def __init__(self, db_path: str, openai_api_key: Optional[str] = None):
        """
        初始化查询工具
        
        Args:
            db_path: SQLite 数据库路径
            openai_api_key: OpenAI API Key (用于语义搜索, 可选)
        """
        self.db_path = db_path
        self.openai_api_key = openai_api_key
        self._init_db()
    
    def _init_db(self):
        """初始化数据库表 (如果不存在)"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 创建 branch_knowledge 表 (如果不存在)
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
        
        # 创建索引
        try:
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_type ON branch_knowledge(knowledge_type)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_created ON branch_knowledge(created_at DESC)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_tags ON branch_knowledge(tags)")
        except:
            pass  # 索引可能已存在
        
        conn.commit()
        conn.close()

        if fts_enabled():
            conn = sqlite3.connect(self.db_path)
            try:
                from task_branch.memory_fts import ensure_knowledge_fts

                ensure_knowledge_fts(conn)
                conn.commit()
            except sqlite3.OperationalError:
                pass
            finally:
                conn.close()
    
    def keyword_search(
        self,
        query: str,
        knowledge_type: Optional[str] = None,
        limit: int = 10,
        min_confidence: float = 0.0
    ) -> List[Dict]:
        """
        关键词搜索 (简单模糊匹配)
        
        Args:
            query: 查询关键词
            knowledge_type: 知识类型 ('pattern' | 'anti-pattern', 可选)
            limit: 返回结果数量限制
            min_confidence: 最小置信度阈值
            
        Returns:
            List[Dict]: 知识记录列表
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        rows = []
        try:
            from task_branch.memory_fts import fts_enabled, fts_search_knowledge

            if fts_enabled():
                rows = fts_search_knowledge(conn, query, knowledge_type=knowledge_type, limit=limit)
        except Exception:
            rows = []

        if not rows:
            # 构造查询 SQL
            sql = "SELECT * FROM branch_knowledge WHERE content LIKE ?"
            params = [f"%{query}%"]
            if knowledge_type:
                sql += " AND knowledge_type = ?"
                params.append(knowledge_type)
            sql += " AND confidence >= ?"
            params.append(min_confidence)
            sql += " ORDER BY confidence DESC, created_at DESC LIMIT ?"
            params.append(limit)
            cursor.execute(sql, params)
            rows = cursor.fetchall()
        
        records = []
        for row in rows:
            if row[3] < min_confidence:
                continue
            records.append(self._row_to_dict(row))
        
        conn.close()
        
        return records
    
    def semantic_search(
        self,
        query: str,
        knowledge_type: Optional[str] = None,
        limit: int = 10,
        min_confidence: float = 0.0
    ) -> List[Dict]:
        """
        语义搜索 (需要 OpenAI embedding API)
        
        Args:
            query: 查询文本
            knowledge_type: 知识类型 (可选)
            limit: 返回结果数量限制
            min_confidence: 最小置信度阈值
            
        Returns:
            List[Dict]: 知识记录列表 (按相似度排序)
        """
        if not self.openai_api_key:
            print("⚠️ 未配置 OpenAI API Key, 使用关键词搜索代替")
            return self.keyword_search(query, knowledge_type, limit, min_confidence)
        
        try:
            import openai
            import numpy as np
            
            # 1. 获取查询的 embedding
            openai.api_key = self.openai_api_key
            query_embedding = self._get_embedding(query)
            
            # 2. 从数据库加载所有记录的 embedding
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            sql = "SELECT * FROM branch_knowledge WHERE embedding IS NOT NULL"
            params = []
            
            if knowledge_type:
                sql += " AND knowledge_type = ?"
                params.append(knowledge_type)
            
            sql += " AND confidence >= ?"
            params.append(min_confidence)
            
            cursor.execute(sql, params)
            
            records = []
            similarities = []
            
            for row in cursor.fetchall():
                record = self._row_to_dict(row)
                
                # 计算余弦相似度
                record_embedding = np.array(json.loads(record["embedding"]))
                query_emb = np.array(query_embedding)
                
                similarity = np.dot(record_embedding, query_emb) / (np.linalg.norm(record_embedding) * np.linalg.norm(query_emb))
                
                records.append(record)
                similarities.append(similarity)
            
            conn.close()
            
            # 3. 按相似度排序
            sorted_indices = np.argsort(similarities)[::-1]  # 降序
            
            # 4. 返回 top-k
            top_records = [records[i] for i in sorted_indices[:limit]]
            
            return top_records
            
        except ImportError:
            print("⚠️ openai 或 numpy 未安装, 使用关键词搜索代替")
            return self.keyword_search(query, knowledge_type, limit, min_confidence)
        except Exception as e:
            print(f"⚠️ 语义搜索失败: {e}, 使用关键词搜索代替")
            return self.keyword_search(query, knowledge_type, limit, min_confidence)
    
    def _get_embedding(self, text: str) -> List[float]:
        """
        获取文本的 embedding (OpenAI text-embedding-3-small)
        
        Args:
            text: 文本
            
        Returns:
            List[float]: embedding 向量 (1536 维)
        """
        import openai
        
        response = openai.embeddings.create(
            model="text-embedding-3-small",
            input=text
        )
        
        return response.data[0].embedding
    
    def hybrid_search(
        self,
        query: str,
        knowledge_type: Optional[str] = None,
        limit: int = 10,
        min_confidence: float = 0.0,
        keyword_weight: float = 0.3,
        semantic_weight: float = 0.7
    ) -> List[Dict]:
        """
        混合搜索 (关键词 + 语义)
        
        Args:
            query: 查询文本
            knowledge_type: 知识类型 (可选)
            limit: 返回结果数量限制
            min_confidence: 最小置信度阈值
            keyword_weight: 关键词搜索权重
            semantic_weight: 语义搜索权重
            
        Returns:
            List[Dict]: 知识记录列表 (按混合分数排序)
        """
        # 1. 关键词搜索
        keyword_results = self.keyword_search(query, knowledge_type, limit * 2, min_confidence)
        
        # 2. 语义搜索
        semantic_results = self.semantic_search(query, knowledge_type, limit * 2, min_confidence)
        
        # 3. 合并结果 (去重)
        merged = {}
        
        for i, record in enumerate(keyword_results):
            record_id = record["id"]
            if record_id not in merged:
                merged[record_id] = {
                    **record,
                    "keyword_rank": i + 1,
                    "semantic_rank": float("inf")
                }
            else:
                merged[record_id]["keyword_rank"] = i + 1
        
        for i, record in enumerate(semantic_results):
            record_id = record["id"]
            if record_id not in merged:
                merged[record_id] = {
                    **record,
                    "keyword_rank": float("inf"),
                    "semantic_rank": i + 1
                }
            else:
                merged[record_id]["semantic_rank"] = i + 1
        
        # 4. 计算混合分数 (Reciprocal Rank Fusion)
        for record_id, record in merged.items():
            keyword_score = 1.0 / (record["keyword_rank"] + 60)  # 60 = constant
            semantic_score = 1.0 / (record["semantic_rank"] + 60)
            
            hybrid_score = keyword_weight * keyword_score + semantic_weight * semantic_score
            
            record["hybrid_score"] = hybrid_score
        
        # 5. 按混合分数排序
        sorted_records = sorted(
            merged.values(),
            key=lambda r: r["hybrid_score"],
            reverse=True
        )
        
        # 6. 返回 top-k
        return sorted_records[:limit]
    
    def get_by_id(self, record_id: str) -> Optional[Dict]:
        """
        根据 ID 获取知识记录
        
        Args:
            record_id: 记录 ID
            
        Returns:
            Optional[Dict]: 知识记录 (如果不存在则返回 None)
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM branch_knowledge WHERE id = ?", (record_id,))
        
        row = cursor.fetchone()
        
        conn.close()
        
        if row:
            return self._row_to_dict(row)
        else:
            return None
    
    def get_by_tags(
        self,
        tags: List[str],
        knowledge_type: Optional[str] = None,
        limit: int = 10
    ) -> List[Dict]:
        """
        根据标签查询
        
        Args:
            tags: 标签列表
            knowledge_type: 知识类型 (可选)
            limit: 返回结果数量限制
            
        Returns:
            List[Dict]: 知识记录列表
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 构造查询 SQL (JSON 数组包含任意标签)
        sql = "SELECT * FROM branch_knowledge WHERE ("
        params = []
        
        conditions = []
        for tag in tags:
            conditions.append("tags LIKE ?")
            params.append(f'%"{tag}"%')
        
        sql += " OR ".join(conditions)
        sql += ")"
        
        if knowledge_type:
            sql += " AND knowledge_type = ?"
            params.append(knowledge_type)
        
        sql += " ORDER BY confidence DESC, created_at DESC LIMIT ?"
        params.append(limit)
        
        cursor.execute(sql, params)
        
        records = []
        for row in cursor.fetchall():
            records.append(self._row_to_dict(row))
        
        conn.close()
        
        return records
    
    def update_usage(self, record_id: str):
        """
        更新使用次数 (每次查询后调用)
        
        Args:
            record_id: 记录 ID
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE branch_knowledge
            SET used_count = used_count + 1,
                last_used_at = ?
            WHERE id = ?
        """, (datetime.now().isoformat(), record_id))
        
        conn.commit()
        conn.close()
    
    def _row_to_dict(self, row: tuple) -> Dict:
        """将数据库行转换为字典（兼容含/不含 embedding 列的 schema）"""
        if len(row) >= 11:
            return {
                "id": row[0],
                "knowledge_type": row[1],
                "content": row[2],
                "confidence": row[3],
                "source_task_id": row[4],
                "source_branch_id": row[5],
                "tags": self._parse_tags(row[6]),
                "embedding": row[7],
                "used_count": row[8] or 0,
                "last_used_at": row[9],
                "created_at": row[10],
            }
        return {
            "id": row[0],
            "knowledge_type": row[1],
            "content": row[2],
            "confidence": row[3],
            "source_task_id": row[4],
            "source_branch_id": row[5],
            "tags": self._parse_tags(row[6]),
            "embedding": None,
            "used_count": row[7] or 0,
            "last_used_at": row[8],
            "created_at": row[9],
        }

    def _parse_tags(self, raw) -> List:
        if not raw:
            return []
        if isinstance(raw, list):
            return raw
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return [str(raw)]
    
    def format_results(self, records: List[Dict], format: str = "markdown") -> str:
        """
        格式化查询结果
        
        Args:
            records: 知识记录列表
            format: 输出格式 ('markdown' | 'json' | 'text')
            
        Returns:
            str: 格式化后的字符串
        """
        if format == "json":
            return json.dumps(records, ensure_ascii=False, indent=2)
        
        elif format == "text":
            lines = []
            for i, record in enumerate(records, 1):
                lines.append(f"{i}. [{record['knowledge_type']}] {record['content']}")
                lines.append(f"   置信度: {record['confidence']:.2f}, 使用次数: {record['used_count']}")
                lines.append("")
            return "\n".join(lines)
        
        else:  # markdown
            lines = []
            lines.append("# 查询结果")
            lines.append("")
            lines.append(f"共找到 {len(records)} 条记录")
            lines.append("")
            
            for i, record in enumerate(records, 1):
                icon = "✅" if record["knowledge_type"] == "pattern" else "❌"
                lines.append(f"## {i}. {icon} {record['content']}")
                lines.append("")
                lines.append(f"- **置信度**: {record['confidence']:.2f}")
                lines.append(f"- **使用次数**: {record['used_count']}")
                if record["tags"]:
                    lines.append(f"- **标签**: {', '.join(record['tags'])}")
                if record["source_task_id"]:
                    lines.append(f"- **来源任务**: {record['source_task_id']}")
                if record["source_branch_id"]:
                    lines.append(f"- **来源分支**: {record['source_branch_id']}")
                lines.append("")
            
            return "\n".join(lines)


def _default_db_path() -> str:
    src_dir = Path(__file__).resolve().parent.parent
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))
    from task_branch.knowledge_config import get_knowledge_db_path

    return get_knowledge_db_path()


def main():
    """CLI 入口"""
    import argparse

    parser = argparse.ArgumentParser(description="知识查询工具")
    parser.add_argument("query", help="查询关键词")
    parser.add_argument("--db", default=_default_db_path(), help="数据库路径")
    parser.add_argument("--type", choices=["pattern", "anti-pattern"], help="知识类型")
    parser.add_argument("--limit", type=int, default=10, help="返回结果数量限制")
    parser.add_argument("--min-confidence", type=float, default=0.0, help="最小置信度阈值")
    parser.add_argument("--mode", choices=["keyword", "semantic", "hybrid"], default="keyword", help="搜索模式")
    parser.add_argument("--format", choices=["markdown", "json", "text"], default="markdown", help="输出格式")
    parser.add_argument("--openai-key", help="OpenAI API Key (用于语义搜索)")
    
    args = parser.parse_args()
    
    # 初始化查询工具
    query_tool = KnowledgeQuery(db_path=args.db, openai_api_key=args.openai_key)
    
    # 执行查询
    if args.mode == "keyword":
        results = query_tool.keyword_search(
            query=args.query,
            knowledge_type=args.type,
            limit=args.limit,
            min_confidence=args.min_confidence
        )
    elif args.mode == "semantic":
        results = query_tool.semantic_search(
            query=args.query,
            knowledge_type=args.type,
            limit=args.limit,
            min_confidence=args.min_confidence
        )
    else:  # hybrid
        results = query_tool.hybrid_search(
            query=args.query,
            knowledge_type=args.type,
            limit=args.limit,
            min_confidence=args.min_confidence
        )
    
    # 更新使用次数
    for record in results:
        query_tool.update_usage(record["id"])
    
    # 输出结果
    output = query_tool.format_results(results, format=args.format)
    print(output)


if __name__ == "__main__":
    main()
