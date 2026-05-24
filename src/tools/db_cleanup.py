"""
数据库清理脚本

功能:
- 删除低价值记录 (置信度 < 0.5 且从未被复用)
- 归档老数据 (> 1 年) 到 JSON 文件
- 采样保留 (> 6 个月的记录只保留 10%)
- 压缩数据库 (VACUUM)

依赖: sqlite3 (内置), os (内置), json (内置), datetime (内置)
"""

import sqlite3
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Any


class DatabaseCleanup:
    """数据库清理器"""
    
    def __init__(self, db_path: str, archive_dir: str = None):
        """
        初始化清理器
        
        Args:
            db_path: SQLite 数据库路径
            archive_dir: 归档目录 (默认为 db_path 同级的 archive/)
        """
        self.db_path = db_path
        
        if archive_dir is None:
            # 默认归档目录: <db_dir>/archive/
            db_dir = Path(db_path).parent
            self.archive_dir = str(db_dir / "archive")
        else:
            self.archive_dir = archive_dir
        
        # 确保归档目录存在
        os.makedirs(self.archive_dir, exist_ok=True)
    
    def cleanup_low_value(self, dry_run: bool = False) -> int:
        """
        清理低价值记录
        
        规则:
        - 置信度 < 0.5
        - 且从未被复用 (used_count = 0)
        - 且创建时间 > 3 个月
        
        Args:
            dry_run: 是否只是模拟 (不实际删除)
            
        Returns:
            int: 删除的记录数
        """
        three_months_ago = (datetime.now() - timedelta(days=90)).isoformat()
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 查询符合条件的记录
        cursor.execute("""
            SELECT id, content, confidence, used_count, created_at
            FROM branch_knowledge
            WHERE confidence < 0.5 
              AND used_count = 0 
              AND created_at < ?
        """, (three_months_ago,))
        
        records = cursor.fetchall()
        
        print(f"📋 找到 {len(records)} 条低价值记录")
        
        if dry_run:
            print("🔍 模拟模式: 不会实际删除")
            for record in records[:10]:  # 只显示前 10 条
                print(f"   - {record[1][:50]}... (置信度: {record[2]}, 创建于: {record[4]})")
            if len(records) > 10:
                print(f"   ... 还有 {len(records) - 10} 条")
            conn.close()
            return len(records)
        
        if not records:
            print("✅ 没有低价值记录需要清理")
            conn.close()
            return 0
        
        # 删除记录
        placeholders = ','.join(['?'] * len(records))
        ids = [r[0] for r in records]
        
        cursor.execute(f"""
            DELETE FROM branch_knowledge
            WHERE id IN ({placeholders})
        """, ids)
        
        deleted_count = cursor.rowcount
        
        conn.commit()
        conn.close()
        
        print(f"✅ 删除了 {deleted_count} 条低价值记录")
        
        return deleted_count
    
    def archive_old_records(self, dry_run: bool = False) -> int:
        """
        归档超老数据 (> 1 年)
        
        规则:
        - 创建时间 > 1 年
        - 归档到 JSON 文件
        - 从数据库删除
        
        Args:
            dry_run: 是否只是模拟 (不实际删除)
            
        Returns:
            int: 归档的记录数
        """
        one_year_ago = (datetime.now() - timedelta(days=365)).isoformat()
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 查询符合条件的记录
        cursor.execute("""
            SELECT * FROM branch_knowledge
            WHERE created_at < ?
        """, (one_year_ago,))
        
        records = cursor.fetchall()
        
        print(f"📋 找到 {len(records)} 条超老记录 (> 1 年)")
        
        if not records:
            print("✅ 没有超老记录需要归档")
            conn.close()
            return 0
        
        # 获取列名
        cursor.execute("PRAGMA table_info(branch_knowledge)")
        columns = [col[1] for col in cursor.fetchall()]
        
        # 转换为字典列表
        record_dicts = []
        for record in records:
            record_dict = {}
            for i, col in enumerate(columns):
                # 解析 JSON 字段
                if col in ["tags", "embedding"] and record[i]:
                    try:
                        record_dict[col] = json.loads(record[i])
                    except:
                        record_dict[col] = record[i]
                else:
                    record_dict[col] = record[i]
            record_dicts.append(record_dict)
        
        # 生成归档文件名
        archive_file = os.path.join(
            self.archive_dir,
            f"branch_knowledge_{one_year_ago[:10]}.json"
        )
        
        if dry_run:
            print(f"🔍 模拟模式: 将归档到 {archive_file}")
            print(f"   - 记录数: {len(records)}")
            conn.close()
            return len(records)
        
        # 写入归档文件
        with open(archive_file, 'w', encoding='utf-8') as f:
            json.dump(record_dicts, f, ensure_ascii=False, indent=2)
        
        print(f"✅ 归档到: {archive_file}")
        
        # 从数据库删除
        placeholders = ','.join(['?'] * len(records))
        ids = [r[0] for r in records]
        
        cursor.execute(f"""
            DELETE FROM branch_knowledge
            WHERE id IN ({placeholders})
        """, ids)
        
        deleted_count = cursor.rowcount
        
        conn.commit()
        conn.close()
        
        print(f"✅ 从数据库删除了 {deleted_count} 条记录")
        
        return deleted_count
    
    def sample_old_records(self, dry_run: bool = False) -> int:
        """
        采样保留老数据 (> 6 个月, < 1 年)
        
        规则:
        - 创建时间 > 6 个月, < 1 年
        - 随机保留 10%
        - 删除其余 90%
        
        Args:
            dry_run: 是否只是模拟 (不实际删除)
            
        Returns:
            int: 删除的记录数
        """
        six_months_ago = (datetime.now() - timedelta(days=180)).isoformat()
        one_year_ago = (datetime.now() - timedelta(days=365)).isoformat()
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 查询符合条件的记录
        cursor.execute("""
            SELECT id, content, confidence, used_count, created_at
            FROM branch_knowledge
            WHERE created_at < ?
              AND created_at >= ?
        """, (six_months_ago, one_year_ago))
        
        records = cursor.fetchall()
        
        print(f"📋 找到 {len(records)} 条老记录 (6-12 个月)")
        
        if len(records) <= 10:
            print("✅ 记录数 <= 10, 全部保留")
            conn.close()
            return 0
        
        # 随机保留 10%
        import random
        random.seed(42)  # 固定种子, 确保可重复
        
        keep_count = max(1, int(len(records) * 0.1))
        keep_indices = set(random.sample(range(len(records)), keep_count))
        
        # 要删除的记录
        delete_ids = [
            records[i][0] for i in range(len(records))
            if i not in keep_indices
        ]
        
        print(f"📊 采样保留: 保留 {keep_count} 条 ({keep_count/len(records)*100:.1f}%), 删除 {len(delete_ids)} 条")
        
        if dry_run:
            print("🔍 模拟模式: 不会实际删除")
            conn.close()
            return len(delete_ids)
        
        if not delete_ids:
            print("✅ 没有记录需要删除")
            conn.close()
            return 0
        
        # 删除记录
        placeholders = ','.join(['?'] * len(delete_ids))
        
        cursor.execute(f"""
            DELETE FROM branch_knowledge
            WHERE id IN ({placeholders})
        """, delete_ids)
        
        deleted_count = cursor.rowcount
        
        conn.commit()
        conn.close()
        
        print(f"✅ 删除了 {deleted_count} 条记录")
        
        return deleted_count
    
    def vacuum_database(self) -> int:
        """
        压缩数据库 (VACUUM)
        
        Returns:
            int: 节省的字节数
        """
        # 获取压缩前大小
        db_size_before = os.path.getsize(self.db_path)
        
        print(f"📊 压缩前数据库大小: {db_size_before / 1024:.2f} KB")
        
        conn = sqlite3.connect(self.db_path)
        
        # 执行 VACUUM
        conn.execute("VACUUM")
        
        conn.close()
        
        # 获取压缩后大小
        db_size_after = os.path.getsize(self.db_path)
        
        saved_bytes = db_size_before - db_size_after
        
        print(f"✅ 压缩完成: {saved_bytes / 1024:.2f} KB 节省")
        print(f"   压缩后大小: {db_size_after / 1024:.2f} KB")
        
        return saved_bytes
    
    def run_full_cleanup(self, dry_run: bool = False) -> Dict[str, int]:
        """
        执行完整清理流程
        
        Args:
            dry_run: 是否只是模拟 (不实际删除)
            
        Returns:
            Dict[str, int]: 各步骤删除的记录数
        """
        print("🚀 开始完整清理流程")
        print(f"   数据库: {self.db_path}")
        print(f"   归档目录: {self.archive_dir}")
        print(f"   模拟模式: {'是' if dry_run else '否'}")
        print()
        
        results = {}
        
        # 1. 清理低价值记录
        print("="*60)
        print("步骤 1/4: 清理低价值记录")
        print("="*60)
        results["low_value"] = self.cleanup_low_value(dry_run)
        print()
        
        # 2. 采样保留老数据
        print("="*60)
        print("步骤 2/4: 采样保留老数据 (6-12 个月)")
        print("="*60)
        results["sampled"] = self.sample_old_records(dry_run)
        print()
        
        # 3. 归档超老数据
        print("="*60)
        print("步骤 3/4: 归档超老数据 (> 1 年)")
        print("="*60)
        results["archived"] = self.archive_old_records(dry_run)
        print()
        
        # 4. 压缩数据库
        print("="*60)
        print("步骤 4/4: 压缩数据库")
        print("="*60)
        results["vacuum_saved_bytes"] = self.vacuum_database()
        print()
        
        # 总结
        print("="*60)
        print("📊 清理总结")
        print("="*60)
        print(f"   低价值记录删除: {results['low_value']} 条")
        print(f"   老数据采样删除: {results['sampled']} 条")
        print(f"   超老数据归档: {results['archived']} 条")
        print(f"   数据库压缩节省: {results['vacuum_saved_bytes'] / 1024:.2f} KB")
        print("="*60)
        
        return results


def _default_db_path() -> str:
    src_dir = Path(__file__).resolve().parent.parent
    import sys
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))
    from task_branch.knowledge_config import get_knowledge_db_path
    return get_knowledge_db_path()


def main():
    """CLI 入口"""
    import argparse
    
    parser = argparse.ArgumentParser(description="数据库清理脚本")
    parser.add_argument("--db", default=_default_db_path(), help="数据库路径")
    parser.add_argument("--archive-dir", help="归档目录 (默认: <db_dir>/archive/)")
    parser.add_argument("--dry-run", action="store_true", help="模拟模式 (不实际删除)")
    parser.add_argument("--low-value", action="store_true", help="只清理低价值记录")
    parser.add_argument("--sample", action="store_true", help="只采样保留老数据")
    parser.add_argument("--archive", action="store_true", help="只归档超老数据")
    parser.add_argument("--vacuum", action="store_true", help="只压缩数据库")
    
    args = parser.parse_args()
    
    # 初始化清理器
    cleanup = DatabaseCleanup(db_path=args.db, archive_dir=args.archive_dir)
    
    # 执行清理
    if args.low_value:
        cleanup.cleanup_low_value(args.dry_run)
    elif args.sample:
        cleanup.sample_old_records(args.dry_run)
    elif args.archive:
        cleanup.archive_old_records(args.dry_run)
    elif args.vacuum:
        cleanup.vacuum_database()
    else:
        # 完整清理
        cleanup.run_full_cleanup(args.dry_run)


if __name__ == "__main__":
    main()
