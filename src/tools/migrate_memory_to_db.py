"""
数据库迁移脚本

功能:
- 解析 MEMORY.md (索引格式)
- 提取失败教训和成功模式
- 迁移到 branch_knowledge 表

依赖: sqlite3 (内置), re (内置)
"""

import sqlite3
import re
import json
from datetime import datetime
from pathlib import Path


def parse_memory_file(memory_path: str) -> list:
    """
    解析 MEMORY.md 文件
    
    Args:
        memory_path: MEMORY.md 文件路径
        
    Returns:
        list: 知识记录列表 [{
            "knowledge_type": "anti-pattern" | "pattern",
            "content": "内容",
            "confidence": 0.8,
            "tags": ["tag1", "tag2"]
        }]
    """
    if not Path(memory_path).exists():
        print(f"⚠️ 文件不存在: {memory_path}")
        return []
    
    with open(memory_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    records = []
    
    # 正则: 匹配失败教训 (❌) 和成功模式 (✅)
    # 格式: - ❌ [日期] 内容 → 理由
    pattern = r'- (❌|✅) \[(\d{4}-\d{2}-\d{2})\] (.+?) → (.+)'
    
    for match in re.finditer(pattern, content):
        icon = match.group(1)
        date = match.group(2)
        title = match.group(3).strip()
        reason = match.group(4).strip()
        
        # 判断类型
        knowledge_type = "anti-pattern" if icon == "❌" else "pattern"
        
        # 构造内容
        full_content = f"{title} → {reason}"
        
        # 提取标签 (从标题提取关键词)
        tags = extract_tags(title)
        
        records.append({
            "knowledge_type": knowledge_type,
            "content": full_content,
            "confidence": 0.8,  # 默认置信度
            "tags": tags,
            "created_at": date
        })
    
    print(f"✅ 解析到 {len(records)} 条记录")
    return records


def extract_tags(text: str) -> list:
    """
    从文本提取标签 (简单实现)
    
    Args:
        text: 文本
        
    Returns:
        list: 标签列表
    """
    # 简单策略: 提取大写字母开头的单词 / 技术名词
    tags = []
    
    # 匹配大写字母开头的技术名词
    tech_pattern = r'\b([A-Z][a-zA-Z0-9]+)\b'
    for match in re.finditer(tech_pattern, text):
        tag = match.group(1).lower()
        if tag not in tags:
            tags.append(tag)
    
    # 如果没有提取到标签，使用默认标签
    if not tags:
        tags = ["general"]
    
    return tags[:5]  # 最多 5 个标签


def migrate_to_db(records: list, db_path: str):
    """
    迁移记录到数据库
    
    Args:
        records: 知识记录列表
        db_path: 数据库路径
    """
    if not records:
        print("⚠️ 没有记录需要迁移")
        return
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 确保表存在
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
    
    # 插入记录
    inserted = 0
    skipped = 0
    
    for record in records:
        # 检查是否已存在 (根据 content 去重)
        cursor.execute("""
            SELECT id FROM branch_knowledge
            WHERE content = ?
        """, (record["content"],))
        
        if cursor.fetchone():
            skipped += 1
            continue
        
        # 插入新记录
        record_id = f"migrated_{datetime.now().strftime('%Y%m%d%H%M%S')}_{inserted}"
        
        cursor.execute("""
            INSERT INTO branch_knowledge
            (id, knowledge_type, content, confidence, tags, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            record_id,
            record["knowledge_type"],
            record["content"],
            record["confidence"],
            json.dumps(record["tags"], ensure_ascii=False),
            record.get("created_at", datetime.now().isoformat())
        ))
        
        inserted += 1
    
    conn.commit()
    conn.close()
    
    print(f"✅ 迁移完成: 插入 {inserted} 条, 跳过 {skipped} 条重复记录")


def _default_db_path() -> str:
    src_dir = Path(__file__).resolve().parent.parent
    import sys
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))
    from task_branch.knowledge_config import get_knowledge_db_path
    return get_knowledge_db_path()


def main():
    """主函数"""
    memory_path = str(Path.home() / ".qclaw/workspace/MEMORY.md")
    db_path = _default_db_path()
    
    print("🚀 开始迁移 MEMORY.md → 数据库")
    print(f"   源文件: {memory_path}")
    print(f"   目标数据库: {db_path}")
    
    # 1. 解析 MEMORY.md
    records = parse_memory_file(memory_path)
    
    if not records:
        print("❌ 没有解析到任何记录")
        return
    
    # 2. 迁移到数据库
    migrate_to_db(records, db_path)
    
    print("🎉 迁移完成！")


if __name__ == "__main__":
    main()
