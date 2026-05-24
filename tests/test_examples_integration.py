"""
集成测试 - 自动化测试所有示例应用

测试内容：
1. 代码优化工具
2. 文档生成器
3. 数据分析管道
4. 完整工作流

运行：
    pytest tests/test_examples_integration.py -v
    
    # 或直接运行
    python tests/test_examples_integration.py
"""

import sys
import os
import asyncio
import tempfile
import shutil
from pathlib import Path
from typing import Dict, Any

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).parent.parent / "examples"))

import pytest

# 导入示例应用
try:
    from code_optimizer import CodeOptimizer
    from doc_generator import DocumentGenerator
    from data_analyzer import DataAnalyzer
except ImportError as e:
    print(f"导入失败: {e}")
    print("请确保在项目根目录运行测试")
    sys.exit(1)


# ==================== 测试配置 ====================

TEST_MODEL = os.getenv("LITELLM_MODEL", "deepseek/deepseek-chat")
TEST_API_KEY = os.getenv("DEEPSEEK_API_KEY") or os.getenv("OPENAI_API_KEY")

# 测试数据
SAMPLE_CODE = """
def calculate_sum(numbers):
    result = 0
    for i in range(len(numbers)):
        result += numbers[i]
    return result

def find_duplicates(items):
    duplicates = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if items[i] == items[j]:
                duplicates.append(items[i])
    return duplicates
"""

SAMPLE_DATA_CSV = """user_id,date,product,category,price,quantity,total
1,2024-01-01,Phone,Electronics,599,1,599
2,2024-01-02,Laptop,Electronics,1299,1,1299
3,2024-01-03,Book,Education,29,3,87
4,2024-01-04,Phone,Electronics,599,2,1198
5,2024-01-05,Tablet,Electronics,399,1,399
"""


# ==================== Fixtures ====================

@pytest.fixture
def temp_db():
    """创建临时数据库"""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        yield str(db_path)


@pytest.fixture
def temp_csv():
    """创建临时 CSV 文件"""
    with tempfile.TemporaryDirectory() as tmpdir:
        csv_path = Path(tmpdir) / "test_data.csv"
        with open(csv_path, 'w', encoding='utf-8') as f:
            f.write(SAMPLE_DATA_CSV)
        yield str(csv_path)


@pytest.fixture
def temp_output():
    """创建临时输出目录"""
    with tempfile.TemporaryDirectory() as tmpdir:
        output_path = Path(tmpdir) / "output.md"
        yield str(output_path)


# ==================== 测试类 ====================

class TestCodeOptimizer:
    """代码优化工具测试"""
    
    @pytest.mark.asyncio
    async def test_optimizer_init(self, temp_db):
        """测试优化器初始化"""
        optimizer = CodeOptimizer(db_path=temp_db, model=TEST_MODEL)
        
        assert optimizer.model == TEST_MODEL
        assert optimizer.fork_policy is not None
        assert optimizer.evaluator is not None
        assert optimizer.merger is not None
    
    @pytest.mark.asyncio
    async def test_optimize_performance(self, temp_db):
        """测试性能优化"""
        optimizer = CodeOptimizer(db_path=temp_db, model=TEST_MODEL)
        
        result = await optimizer.optimize(
            code="def slow(n): return sum(range(n))",
            target="performance",
            language="python"
        )
        
        # 验证返回结构
        assert "task_id" in result
        assert "original_code" in result
        assert "optimized_code" in result
        assert "original_score" in result
        assert "optimized_score" in result
        assert "improvement" in result
        assert "branches" in result
        
        # 验证类型
        assert isinstance(result["original_score"], (int, float))
        assert isinstance(result["optimized_score"], (int, float))
        assert isinstance(result["branches"], int)
        assert result["branches"] >= 1
    
    @pytest.mark.asyncio
    async def test_optimize_readability(self, temp_db):
        """测试可读性优化"""
        optimizer = CodeOptimizer(db_path=temp_db, model=TEST_MODEL)
        
        result = await optimizer.optimize(
            code=SAMPLE_CODE,
            target="readability",
            language="python"
        )
        
        assert result is not None
        assert result["original_score"] > 0
    
    @pytest.mark.asyncio
    async def test_optimize_security(self, temp_db):
        """测试安全性优化"""
        optimizer = CodeOptimizer(db_path=temp_db, model=TEST_MODEL)
        
        result = await optimizer.optimize(
            code="def unsafe(user_input): return eval(user_input)",
            target="security",
            language="python"
        )
        
        assert result is not None


class TestDocumentGenerator:
    """文档生成器测试"""
    
    @pytest.mark.asyncio
    async def test_generator_init(self, temp_db):
        """测试生成器初始化"""
        generator = DocumentGenerator(db_path=temp_db, model=TEST_MODEL)
        
        assert generator.model == TEST_MODEL
        assert generator.fork_policy is not None
    
    @pytest.mark.asyncio
    async def test_generate_technical_doc(self, temp_db):
        """测试技术文档生成"""
        generator = DocumentGenerator(db_path=temp_db, model=TEST_MODEL)
        
        result = await generator.generate(
            topic="FastAPI 入门",
            doc_type="technical"
        )
        
        # 验证返回结构
        assert "task_id" in result
        assert "topic" in result
        assert "doc_type" in result
        assert "content" in result
        assert "word_count" in result
        
        # 验证内容
        assert len(result["content"]) > 100
        assert result["word_count"] > 0
    
    @pytest.mark.asyncio
    async def test_generate_user_guide(self, temp_db):
        """测试用户手册生成"""
        generator = DocumentGenerator(db_path=temp_db, model=TEST_MODEL)
        
        result = await generator.generate(
            topic="用户注册流程",
            doc_type="user_guide"
        )
        
        assert result is not None
        assert result["doc_type"] == "user_guide"
    
    @pytest.mark.asyncio
    async def test_generate_api_doc(self, temp_db):
        """测试 API 文档生成"""
        generator = DocumentGenerator(db_path=temp_db, model=TEST_MODEL)
        
        result = await generator.generate(
            topic="用户管理 API",
            doc_type="api"
        )
        
        assert result is not None
        assert "API" in result["content"] or "api" in result["content"].lower()
    
    @pytest.mark.asyncio
    async def test_generate_with_output(self, temp_db, temp_output):
        """测试文档生成并保存"""
        generator = DocumentGenerator(db_path=temp_db, model=TEST_MODEL)
        
        result = await generator.generate(
            topic="测试文档",
            doc_type="technical",
            output_file=temp_output
        )
        
        # 验证文件已保存
        assert Path(temp_output).exists()
        content = Path(temp_output).read_text(encoding='utf-8')
        assert len(content) > 0


class TestDataAnalyzer:
    """数据分析管道测试"""
    
    @pytest.mark.asyncio
    async def test_analyzer_init(self, temp_db):
        """测试分析器初始化"""
        analyzer = DataAnalyzer(db_path=temp_db, model=TEST_MODEL)
        
        assert analyzer.model == TEST_MODEL
        assert analyzer.fork_policy is not None
    
    @pytest.mark.asyncio
    async def test_load_data_info(self, temp_db, temp_csv):
        """测试数据加载"""
        analyzer = DataAnalyzer(db_path=temp_db, model=TEST_MODEL)
        
        data_info = await analyzer._load_data_info(temp_csv)
        
        # 验证数据结构
        assert "rows" in data_info
        assert "columns" in data_info
        assert "column_names" in data_info
        assert data_info["rows"] > 0
        assert data_info["columns"] > 0
    
    @pytest.mark.asyncio
    async def test_statistical_analysis(self, temp_db, temp_csv):
        """测试统计分析"""
        analyzer = DataAnalyzer(db_path=temp_db, model=TEST_MODEL)
        
        result = await analyzer.analyze(
            data_path=temp_csv,
            analysis_type="statistical"
        )
        
        # 验证返回结构
        assert "task_id" in result
        assert "data_path" in result
        assert "data_info" in result
        assert "analysis_type" in result
        assert "analysis" in result
        assert "report" in result
        
        # 验证分析内容
        assert result["analysis_type"] == "statistical"
        assert "summary" in result["analysis"] or "insights" in result["analysis"]
    
    @pytest.mark.asyncio
    async def test_ml_analysis(self, temp_db, temp_csv):
        """测试机器学习分析"""
        analyzer = DataAnalyzer(db_path=temp_db, model=TEST_MODEL)
        
        result = await analyzer.analyze(
            data_path=temp_csv,
            analysis_type="ml",
            target="total"
        )
        
        assert result is not None
        assert result["analysis_type"] == "ml"
    
    @pytest.mark.asyncio
    async def test_analysis_with_output(self, temp_db, temp_csv, temp_output):
        """测试分析并保存报告"""
        analyzer = DataAnalyzer(db_path=temp_db, model=TEST_MODEL)
        
        result = await analyzer.analyze(
            data_path=temp_csv,
            analysis_type="statistical",
            output_file=temp_output
        )
        
        # 验证文件已保存
        assert Path(temp_output).exists()
        content = Path(temp_output).read_text(encoding='utf-8')
        assert len(content) > 0
        assert "数据分析报告" in content


class TestIntegration:
    """集成测试 - 完整工作流"""
    
    @pytest.mark.asyncio
    async def test_full_workflow(self, temp_db, temp_csv, temp_output):
        """测试完整工作流"""
        print("\n" + "=" * 60)
        print("完整工作流测试")
        print("=" * 60)
        
        # 1. 数据分析
        print("\n[1/3] 数据分析...")
        analyzer = DataAnalyzer(db_path=temp_db, model=TEST_MODEL)
        analysis_result = await analyzer.analyze(
            data_path=temp_csv,
            analysis_type="statistical"
        )
        assert analysis_result is not None
        print("   [OK] 数据分析完成")
        
        # 2. 基于分析结果生成文档
        print("\n[2/3] 文档生成...")
        doc_generator = DocumentGenerator(db_path=temp_db, model=TEST_MODEL)
        doc_result = await doc_generator.generate(
            topic="数据分析结果报告",
            doc_type="technical",
            context=str(analysis_result["analysis"])
        )
        assert doc_result is not None
        print("   [OK] 文档生成完成")
        
        # 3. 优化示例代码
        print("\n[3/3] 代码优化...")
        code_optimizer = CodeOptimizer(db_path=temp_db, model=TEST_MODEL)
        optimize_result = await code_optimizer.optimize(
            code="def analyze(data): return sum(data)",
            target="performance"
        )
        assert optimize_result is not None
        print("   [OK] 代码优化完成")
        
        print("\n" + "=" * 60)
        print("[SUCCESS] 完整工作流测试通过")
        print("=" * 60)
    
    @pytest.mark.asyncio
    async def test_multi_task_workflow(self, temp_db):
        """测试多任务工作流"""
        print("\n" + "=" * 60)
        print("多任务工作流测试")
        print("=" * 60)
        
        tasks = []
        
        # 并行执行多个任务
        async def task1():
            optimizer = CodeOptimizer(db_path=temp_db, model=TEST_MODEL)
            return await optimizer.optimize("def f(x): return x*x", "performance")
        
        async def task2():
            generator = DocumentGenerator(db_path=temp_db, model=TEST_MODEL)
            return await generator.generate("API 设计", "api")
        
        # 并行执行
        results = await asyncio.gather(task1(), task2())
        
        assert results[0] is not None
        assert results[1] is not None
        
        print("\n[OK] 多任务并行测试通过")


class TestErrorHandling:
    """错误处理测试"""
    
    @pytest.mark.asyncio
    async def test_invalid_analysis_type(self, temp_db, temp_csv):
        """测试无效分析类型"""
        analyzer = DataAnalyzer(db_path=temp_db, model=TEST_MODEL)
        
        # 应该回退到默认分析类型
        result = await analyzer.analyze(
            data_path=temp_csv,
            analysis_type="invalid_type"
        )
        
        assert result is not None
    
    @pytest.mark.asyncio
    async def test_invalid_doc_type(self, temp_db):
        """测试无效文档类型"""
        generator = DocumentGenerator(db_path=temp_db, model=TEST_MODEL)
        
        # 应该回退到默认文档类型
        result = await generator.generate(
            topic="测试",
            doc_type="invalid_type"
        )
        
        assert result is not None


# ==================== 主函数 ====================

async def run_all_tests():
    """运行所有测试（不使用 pytest）"""
    print("=" * 60)
    print("Task Branch Optimization v2.0")
    print("集成测试 - 自动化测试所有示例应用")
    print("=" * 60)
    print()
    
    # 创建临时目录
    with tempfile.TemporaryDirectory() as tmpdir:
        temp_db = Path(tmpdir) / "test.db"
        temp_csv = Path(tmpdir) / "test_data.csv"
        temp_output = Path(tmpdir) / "output.md"
        
        # 创建测试数据
        with open(temp_csv, 'w', encoding='utf-8') as f:
            f.write(SAMPLE_DATA_CSV)
        
        passed = 0
        failed = 0
        
        # 测试 1: 代码优化
        print("[测试 1] 代码优化工具")
        print("-" * 60)
        try:
            optimizer = CodeOptimizer(db_path=str(temp_db), model=TEST_MODEL)
            result = await optimizer.optimize(
                code="def slow(n): return sum(range(n))",
                target="performance"
            )
            print(f"[OK] 原始评分: {result['original_score']:.1f}")
            print(f"[OK] 优化评分: {result['optimized_score']:.1f}")
            print(f"[OK] 分支数量: {result['branches']}")
            passed += 1
        except Exception as e:
            print(f"[ERROR] {e}")
            failed += 1
        print()
        
        # 测试 2: 文档生成
        print("[测试 2] 文档生成器")
        print("-" * 60)
        try:
            generator = DocumentGenerator(db_path=str(temp_db), model=TEST_MODEL)
            result = await generator.generate(
                topic="FastAPI 入门",
                doc_type="technical"
            )
            print(f"[OK] 文档类型: {result['doc_type']}")
            print(f"[OK] 字数: {result['word_count']}")
            passed += 1
        except Exception as e:
            print(f"[ERROR] {e}")
            failed += 1
        print()
        
        # 测试 3: 数据分析
        print("[测试 3] 数据分析管道")
        print("-" * 60)
        try:
            analyzer = DataAnalyzer(db_path=str(temp_db), model=TEST_MODEL)
            result = await analyzer.analyze(
                data_path=str(temp_csv),
                analysis_type="statistical"
            )
            print(f"[OK] 分析类型: {result['analysis_type']}")
            print(f"[OK] 数据行数: {result['data_info']['rows']}")
            passed += 1
        except Exception as e:
            print(f"[ERROR] {e}")
            failed += 1
        print()
        
        # 测试 4: 完整工作流
        print("[测试 4] 完整工作流")
        print("-" * 60)
        try:
            # 数据分析 → 文档生成 → 代码优化
            analyzer = DataAnalyzer(db_path=str(temp_db), model=TEST_MODEL)
            analysis = await analyzer.analyze(str(temp_csv), "statistical")
            
            generator = DocumentGenerator(db_path=str(temp_db), model=TEST_MODEL)
            doc = await generator.generate("数据分析报告", "technical")
            
            optimizer = CodeOptimizer(db_path=str(temp_db), model=TEST_MODEL)
            opt = await optimizer.optimize("def f(x): return x*x", "performance")
            
            print(f"[OK] 数据分析: {analysis['analysis_type']}")
            print(f"[OK] 文档生成: {doc['word_count']} 字")
            print(f"[OK] 代码优化: {opt['optimized_score']:.1f}")
            passed += 1
        except Exception as e:
            print(f"[ERROR] {e}")
            failed += 1
        print()
        
        # 输出总结
        print("=" * 60)
        print("测试总结")
        print("=" * 60)
        print(f"通过: {passed}/4")
        print(f"失败: {failed}/4")
        print()
        
        if failed == 0:
            print("[SUCCESS] 所有测试通过!")
        else:
            print(f"[WARNING] {failed} 个测试失败")
        print()
        
        return failed == 0


if __name__ == "__main__":
    # 检查 API Key
    if not TEST_API_KEY:
        print("[ERROR] 请设置 API Key:")
        print("  export DEEPSEEK_API_KEY=your_key")
        print("  或")
        print("  export OPENAI_API_KEY=your_key")
        sys.exit(1)
    
    # 运行测试
    success = asyncio.run(run_all_tests())
    sys.exit(0 if success else 1)
