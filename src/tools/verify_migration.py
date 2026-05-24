"""
迁移验证脚本

功能:
- 验证 branch_knowledge 表数据
- 对比 MEMORY.md 和数据库记录数
- 检查数据完整性

依赖: sqlite3 (内置), re (内置)
"""

import sqlite3
import re
from pathlib import Path
from datetime import datetime


def verify_migration(db_path: str, memory_path: str) -> dict:
    """
    验证迁移结果
    
    Args:
        db_path: 数据库路径
        memory_path: MEMORY.md 路径
        
    Returns:
        dict: 验证结果
    """
    report = {
        "db_count": 0,
        "memory_count": 0,
        "matched": 0,
        "mismatched": 0,
        "errors": []
    }
    
    # 1. 统计数据库记录数
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM branch_knowledge")
        report["db_count"] = cursor.fetchone()[0]
        
        # 获取所有 content 用于对比
        cursor.execute("SELECT content FROM branch_knowledge ORDER BY created_at")
        db_contents = [row[0] for row in cursor.fetchall()]
        
        conn.close()
        
    except Exception as e:
        report["errors"].append(f"数据库查询失败: {e}")
        return report
    
    # 2. 统计 MEMORY.md 记录数
    try:
        if not Path(memory_path).exists():
            report["errors"].append(f"MEMORY.md 不存在: {memory_path}")
            return report
        
        with open(memory_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 正则: 匹配失败教训 (❌) 和成功模式 (✅)
        pattern = r'- (❌|✅) \[(\d{4}-\d{2}-\d{2})\] (.+?) → (.+)'
        matches = re.findall(pattern, content)
        
        report["memory_count"] = len(matches)
        memory_contents = [f"{m[2].strip()} → {m[3].strip()}" for m in matches]
        
    except Exception as e:
        report["errors"].append(f"MEMORY.md 解析失败: {e}")
        return report
    
    # 3. 对比
    matched = 0
    for mem_content in memory_contents:
        # 简单匹配: 如果数据库中有包含关键句的记录
        for db_content in db_contents:
            if mem_content in db_content or db_content in mem_content:
                matched += 1
                break
    
    report["matched"] = matched
    report["mismatched"] = report["memory_count"] - matched
    
    return report


def print_report(report: dict):
    """打印验证报告"""
    print("\n" + "="*60)
    print("📊 迁移验证报告")
    print("="*60)
    
    print(f"\n📁 数据库记录数: {report['db_count']}")
    print(f"📄 MEMORY.md 记录数: {report['memory_count']}")
    print(f"✅ 匹配记录数: {report['matched']}")
    print(f"⚠️  不匹配记录数: {report['mismatched']}")
    
    if report['errors']:
        print(f"\n❌ 错误:")
        for error in report['errors']:
            print(f"   - {error}")
    
    # 计算迁移成功率
    if report['memory_count'] > 0:
        success_rate = (report['matched'] / report['memory_count']) * 100
        print(f"\n📈 迁移成功率: {success_rate:.1f}%")
    
    print("\n" + "="*60)
    
    # 建议
    if report['mismatched'] > 0:
        print("\n💡 建议:")
        print(f"   - 有 {report['mismatched']} 条记录未匹配")
        print(f"   - 可能原因: 格式变化 / 内容截断 / 重复记录")
        print(f"   - 可运行: python migrate_memory_to_db.py --force 强制重新迁移")
    
    print("")


def _default_db_path() -> str:
    src_dir = Path(__file__).resolve().parent.parent
    import sys
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))
    from task_branch.knowledge_config import get_knowledge_db_path
    return get_knowledge_db_path()


def main():
    """主函数"""
    db_path = _default_db_path()
    memory_path = str(Path.home() / ".qclaw/workspace/MEMORY.md")
    
    print("🚀 开始验证迁移结果...")
    print(f"   数据库: {db_path}")
    print(f"   MEMORY.md: {memory_path}")
    
    # 验证
    report = verify_migration(db_path, memory_path)
    
    # 打印报告
    print_report(report)
    
    # 返回退出码
    return 0 if report['mismatched'] == 0 else 1


if __name__ == "__main__":
    exit(main())
