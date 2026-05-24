"""
统一修复脚本 - 修复所有代码问题
"""

import re
import sys
from pathlib import Path

def fix_file(filepath: str, fixes: list):
    """
    修复文件
    
    Args:
        filepath: 文件路径
        fixes: 修复列表 [(old_text, new_text), ...]
    """
    print(f"\n🔧 修复: {filepath}")
    
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        
        original_content = content
        
        for i, (old_text, new_text) in enumerate(fixes, 1):
            if old_text in content:
                content = content.replace(old_text, new_text)
                print(f"  ✅ 修复 {i}: 成功")
            else:
                print(f"  ⚠️ 修复 {i}: 未找到匹配文本（跳过）")
        
        if content != original_content:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(content)
            print(f"  ✅ 文件已更新")
        else:
            print(f"  ⚠️ 文件无变化")
        
    except Exception as e:
        print(f"  ❌ 错误: {e}")

def main():
    base_dir = Path(__file__).parent / "src" / "task_branch"
    
    # 1. 修复 adaptive_fork_policy.py
    fix_file(
        base_dir / "adaptive_fork_policy.py",
        [
            # 修复 JSON 示例语法
            (
                '{{"decision": "A" | "B",\n',
                '{"decision": "A" | "B",\n'
            ),
            (
                '  "confidence": <0-1 之间的置信度>\n}}',
                '  "confidence": <0-1 之间的置信度>\n}'
            ),
        ]
    )
    
    # 2. 修复 incremental_evaluator.py
    # 添加 litellm 导入错误处理
    fix_file(
        base_dir / "incremental_evaluator.py",
        [
            (
                '        import litellm\n        \n        try:',
                '        try:\n            import litellm'
            ),
        ]
    )
    
    # 3. 修复 smart_merger.py
    # 添加 litellm 导入错误处理
    fix_file(
        base_dir / "smart_merger.py",
        [
            (
                '        import litellm\n        \n        try:',
                '        try:\n            import litellm'
            ),
        ]
    )
    
    print("\n✅ 所有修复完成！")

if __name__ == "__main__":
    main()
