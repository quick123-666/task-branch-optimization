#!/usr/bin/env python3
"""
快速测试脚本 - 验证三个示例应用

运行所有示例，输出测试结果
"""

import sys
import os
import asyncio
from pathlib import Path

# 添加 src/ 到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))


async def test_code_optimizer():
    """测试代码优化工具"""
    print("=" * 60)
    print("[测试 1/3] 代码优化工具")
    print("=" * 60)
    print()
    
    try:
        from code_optimizer import CodeOptimizer
        
        optimizer = CodeOptimizer(
            db_path="data/test_optimizer.db",
            model="deepseek/deepseek-chat"
        )
        
        code = "def slow(n): return sum(range(n))"
        result = await optimizer.optimize(code, "performance", "python")
        
        print(f"[OK] 代码优化测试通过")
        print(f"     原始评分: {result['original_score']:.1f}")
        print(f"     优化评分: {result['optimized_score']:.1f}")
        print(f"     改进: +{result['improvement']:.1f}")
        print()
        
        return True
    except Exception as e:
        print(f"[ERROR] 代码优化测试失败: {e}")
        print()
        return False


async def test_doc_generator():
    """测试文档生成器"""
    print("=" * 60)
    print("[测试 2/3] 文档生成器")
    print("=" * 60)
    print()
    
    try:
        from doc_generator import DocumentGenerator
        
        generator = DocumentGenerator(
            db_path="data/test_docgen.db",
            model="deepseek/deepseek-chat"
        )
        
        result = await generator.generate(
            topic="Python 入门",
            doc_type="tutorial"
        )
        
        print(f"[OK] 文档生成测试通过")
        print(f"     字数: {result['word_count']}")
        print(f"     类型: {result['doc_type']}")
        print()
        
        return True
    except Exception as e:
        print(f"[ERROR] 文档生成测试失败: {e}")
        print()
        return False


async def test_data_analyzer():
    """测试数据分析管道"""
    print("=" * 60)
    print("[测试 3/3] 数据分析管道")
    print("=" * 60)
    print()
    
    try:
        from data_analyzer import DataAnalyzer
        
        analyzer = DataAnalyzer(
            db_path="data/test_analyzer.db",
            model="deepseek/deepseek-chat"
        )
        
        result = await analyzer.analyze(
            data_path="data/sample.csv",
            analysis_type="statistical"
        )
        
        print(f"[OK] 数据分析测试通过")
        print(f"     数据行数: {result['data_info']['rows']}")
        print(f"     分析类型: {result['analysis_type']}")
        print()
        
        return True
    except Exception as e:
        print(f"[ERROR] 数据分析测试失败: {e}")
        print()
        return False


async def main():
    """运行所有测试"""
    print("=" * 60)
    print("Task Branch Optimization v2.0 - 示例应用测试")
    print("=" * 60)
    print()
    
    # 确保数据目录存在
    os.makedirs("data", exist_ok=True)
    
    # 运行测试
    results = []
    
    # 测试 1: 代码优化
    results.append(await test_code_optimizer())
    
    # 测试 2: 文档生成
    results.append(await test_doc_generator())
    
    # 测试 3: 数据分析
    results.append(await test_data_analyzer())
    
    # 输出总结
    print("=" * 60)
    print("测试总结")
    print("=" * 60)
    print()
    
    passed = sum(results)
    total = len(results)
    
    print(f"通过: {passed}/{total}")
    print(f"失败: {total - passed}/{total}")
    print()
    
    if passed == total:
        print("[SUCCESS] 所有测试通过!")
    else:
        print("[WARNING] 部分测试失败")
    
    print()
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
