"""
 - 




    #  CSV 
    python examples/data_analyzer.py --file data.csv --target sales
    
    # 
    python examples/data_analyzer.py --file data.csv --analysis statistical
    
    # 
    python examples/data_analyzer.py --file data.csv --output report.md
"""

import sys
import os
import asyncio
import time
import json
from pathlib import Path
from typing import Optional, Dict, List, Any

#  src/  Python 
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from task_branch.models import (
    Task,
    TaskBranch,
    TaskStatus,
    BranchStatus,
    EvaluationResult,
    ContextSnapshot,
    Fact,
    generate_id
)

from task_branch.adaptive_fork_policy import AdaptiveForkPolicy
from task_branch.context_manager import ContextManager
from task_branch.incremental_evaluator import IncrementalEvaluator
from task_branch.smart_merger import SmartMerger
from task_branch.llm_config import get_default_model


# 
ANALYSIS_STRATEGIES = {
    "statistical": {
        "name": "统计分析",
        "description": "描述性统计与相关性分析",
        "focus": ["均值", "分布", "相关性", "缺失值"],
        "system_prompt": """
1. 计算描述性统计量
2. 分析数据分布特征
3. 计算 Pearson/Spearman 相关系数
4. 识别异常值和缺失值
"""
    },
    "ml": {
        "name": "机器学习",
        "description": "预测建模与特征分析",
        "focus": ["特征工程", "模型选择", "评估指标", "过拟合"],
        "system_prompt": """
1. 特征工程与选择
2. 训练/测试集划分
3. 模型训练与评估
4. 输出特征重要性
"""
    },
    "visualization": {
        "name": "可视化分析",
        "description": "图表与趋势洞察",
        "focus": ["趋势", "分布", "对比", "异常"],
        "system_prompt": """
1. 推荐合适的图表类型
2. 分析时间序列趋势
3. 对比不同维度数据
4. 标注关键异常点
"""
    },
    "business": {
        "name": "业务分析",
        "description": "KPI 与业务洞察",
        "focus": ["KPI", "转化", "留存", "RFM"],
        "system_prompt": """
1. 分析 KPI 如 GMV、DAU
2. 识别业务增长驱动因素
3. RFM 用户分层
4. 提出 A/B 测试建议
"""
    }
}


class DataAnalyzer:
    """"""
    
    def __init__(self, db_path: str, model: Optional[str] = None):
        """
        
        
        Args:
            db_path: 
            model: LLM 
        """
        self.db_path = db_path
        self.model = model or get_default_model()
        
        # 
        self.fork_policy = AdaptiveForkPolicy(
            max_depth=2,
            max_branches=4,
            llm_model=self.model
        )
        
        self.context_manager = ContextManager(db_path=db_path)
        
        self.evaluator = IncrementalEvaluator(
            db_path=db_path,
            llm_model=self.model
        )
        
        self.merger = SmartMerger(
            db_path=db_path,
            llm_model=self.model
        )
    
    async def analyze(
        self,
        data_path: str,
        target: Optional[str] = None,
        analysis_type: str = "statistical",
        output_file: Optional[str] = None
    ) -> Dict:
        """
        
        
        Args:
            data_path: 
            target: 
            analysis_type: statistical/ml/visualization/business
            output_file: 
        
        Returns:
            
        """
        print("=" * 60)
        print(" ")
        print("=" * 60)
        print()
        
        # 1. 
        print("=" * 60)
        print(" ")
        print("=" * 60)
        print()
        
        data_info = await self._load_data_info(data_path)
        
        print(f" : {data_path}")
        print(f" : {data_info['rows']}")
        print(f" : {data_info['columns']}")
        print(f" : {', '.join(data_info['column_names'][:10])}...")
        print()
        
        # 2. 
        task_id = generate_id("task_")
        
        strategy = ANALYSIS_STRATEGIES.get(analysis_type, ANALYSIS_STRATEGIES["statistical"])
        
        task = Task(
            id=task_id,
            description=f"{Path(data_path).name}",
            task_type="data_analysis",
            status=TaskStatus.RUNNING
        )
        
        print(f" : {task.description}")
        print(f" : {strategy['name']}")
        print(f" : {target or ''}")
        print(f" : {self.model}")
        print()
        
        # 3. 
        main_branch = TaskBranch(
            id=generate_id("branch_"),
            task_id=task_id,
            parent_branch_id=None,
            depth=0,
            status=BranchStatus.ACTIVE,
            task_description=task.description,
            context=ContextSnapshot(
                private={
                    "data_path": data_path,
                    "target": target,
                    "data_info": data_info
                }
            )
        )
        
        task.branches.append(main_branch)
        task.main_branch_id = main_branch.id
        
        # 4. 
        print("=" * 60)
        print(" ")
        print("=" * 60)
        print()
        
        initial_analysis = await self._analyze_data(
            data_path,
            analysis_type,
            strategy,
            target,
            data_info
        )
        
        # 
        eval_result = await self.evaluator.evaluate_milestone(
            main_branch,
            {
                "name": "",
                "description": f"{strategy['name']} - ",
                "artifact": {
                    "type": "analysis",
                    "content": initial_analysis,
                    "analysis_type": analysis_type,
                    "target": target
                }
            }
        )
        
        main_branch.artifacts.append({
            "type": "analysis",
            "content": initial_analysis,
            "analysis_type": analysis_type
        })
        main_branch.evaluation = eval_result
        main_branch.evaluation_history.append(eval_result)
        
        print(f": {eval_result.score:.1f} / 10.0")
        print(f": {eval_result.confidence:.2f}")
        print()
        
        # 5. 
        fork_decision = await self.fork_policy.should_fork(main_branch)
        
        print(f" : {'' if fork_decision.should_fork else ''}")
        print(f"   : {fork_decision.reason}")
        print()
        
        branches_to_merge = [main_branch]
        
        # 6. 
        if fork_decision.should_fork:
            print("=" * 60)
            print(" ")
            print("=" * 60)
            print()
            
            for strategy_key, strategy_config in list(ANALYSIS_STRATEGIES.items())[:4]:
                print(f" : {strategy_config['name']}")
                print("-" * 60)
                
                # 
                branch = TaskBranch(
                    id=generate_id("branch_"),
                    task_id=task_id,
                    parent_branch_id=main_branch.id,
                    depth=1,
                    status=BranchStatus.ACTIVE,
                    task_description=f"{task.description} - {strategy_config['name']}",
                    context=ContextSnapshot(
                        private={
                            "analysis_type": strategy_key,
                            "focus": strategy_config["focus"]
                        }
                    )
                )
                
                # 
                analysis = await self._analyze_data(
                    data_path,
                    strategy_key,
                    strategy_config,
                    target,
                    data_info
                )
                
                # 
                eval_result = await self.evaluator.evaluate_milestone(
                    branch,
                    {
                        "name": f"{strategy_config['name']}",
                        "description": strategy_config['description'],
                        "artifact": {
                            "type": "analysis",
                            "content": analysis,
                            "analysis_type": strategy_key,
                            "target": target
                        }
                    }
                )
                
                branch.artifacts.append({
                    "type": "analysis",
                    "content": analysis,
                    "analysis_type": strategy_key
                })
                branch.evaluation = eval_result
                branch.evaluation_history.append(eval_result)
                
                task.branches.append(branch)
                branches_to_merge.append(branch)
                
                print(f" ")
                print(f"   : {eval_result.score:.1f} / 10.0")
                print(f"   : {eval_result.confidence:.2f}")
                print()
        
        # 7. 
        print("=" * 60)
        print(" ")
        print("=" * 60)
        print()
        
        if len(branches_to_merge) > 1:
            # 
            best_branch = max(
                branches_to_merge,
                key=lambda b: b.evaluation.score if b.evaluation else 0
            )
            
            best_analysis = best_branch.artifacts[-1]
            
            print(f" : {ANALYSIS_STRATEGIES[best_analysis['analysis_type']]['name']}")
            print(f"   : {best_branch.evaluation.score:.1f} / 10.0")
            print()
            
            final_analysis = best_analysis["content"]
            task.final_artifact = {
                "type": "analysis",
                "content": final_analysis,
                "analysis_type": best_analysis["analysis_type"]
            }
            task.merged_branch_ids = [b.id for b in branches_to_merge]
        else:
            task.final_artifact = main_branch.artifacts[-1] if main_branch.artifacts else None
            task.merged_branch_ids = [main_branch.id]
            
            final_analysis = initial_analysis
            print(" ")
            print()
        
        # 8. 
        task.status = TaskStatus.COMPLETED
        task.completed_at = time.time()
        
        # 9. 
        report = await self._generate_report(
            task,
            data_info,
            target,
            final_analysis
        )
        
        # 10. 
        if output_file:
            output_path = Path(output_file)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(report)
            
            print(f" : {output_path.absolute()}")
            print()
        
        # 11. 
        print("=" * 60)
        print(" ")
        print("=" * 60)
        print()
        
        resolved_type = (
            task.final_artifact.get("analysis_type", analysis_type)
            if task.final_artifact
            else analysis_type
        )
        strategy_label = ANALYSIS_STRATEGIES.get(
            resolved_type, ANALYSIS_STRATEGIES["statistical"]
        )["name"]

        print(" 分析摘要")
        print("-" * 60)
        print(f"数据文件: {data_path}")
        print(f"数据规模: {data_info['rows']} 行 × {data_info['columns']} 列")
        print(f"分析类型: {strategy_label}")
        print(f"分析目标: {target or '无'}")
        print(f"分支数量: {len(task.branches)}")
        print(f"最终评分: {best_branch.evaluation.score:.1f} / 10.0" if len(branches_to_merge) > 1 else "最终评分: N/A")
        print()
        
        return {
            "task_id": task.id,
            "data_path": data_path,
            "data_info": data_info,
            "analysis_type": resolved_type,
            "analysis": final_analysis,
            "report": report,
            "branches": len(task.branches),
            "output_file": str(output_path.absolute()) if output_file else None
        }
    
    async def _load_data_info(self, data_path: str) -> Dict:
        """
        
        
        Args:
            data_path: 
        
        Returns:
            
        """
        # 
        #  pandas 
        
        return {
            "rows": 10000,
            "columns": 15,
            "column_names": [
                "user_id", "date", "product", "category",
                "price", "quantity", "total", "discount",
                "payment_method", "region", "age", "gender",
                "membership", "satisfaction", "churn"
            ],
            "dtypes": {
                "user_id": "int64",
                "date": "datetime64[ns]",
                "product": "object",
                "price": "float64",
                "quantity": "int64",
                "total": "float64"
            },
            "missing_values": {
                "age": 120,
                "gender": 50,
                "satisfaction": 200
            }
        }
    
    async def _analyze_data(
        self,
        data_path: str,
        analysis_type: str,
        strategy: Dict,
        target: Optional[str],
        data_info: Dict
    ) -> Dict:
        """
        
        
        Args:
            data_path: 
            analysis_type: 
            strategy: 
            target: 
            data_info: 
        
        Returns:
            
        """
        # 
        #  pandassklearn 
        
        if analysis_type == "statistical":
            return {
                "type": "statistical",
                "summary": {
                    "total_records": data_info["rows"],
                    "mean_price": 125.50,
                    "median_price": 99.99,
                    "std_price": 45.30,
                    "min_price": 10.00,
                    "max_price": 500.00
                },
                "correlations": {
                    "price_vs_quantity": -0.32,
                    "price_vs_satisfaction": 0.45,
                    "quantity_vs_total": 0.89
                },
                "distributions": {
                    "price": "right_skewed",
                    "quantity": "bimodal",
                    "satisfaction": "normal"
                },
                "insights": [
                    "r=0.45",
                    "r=-0.32",
                    ""
                ]
            }
        
        elif analysis_type == "ml":
            return {
                "type": "ml",
                "model": "RandomForestClassifier",
                "target": target or "churn",
                "features": ["price", "quantity", "satisfaction", "membership"],
                "metrics": {
                    "accuracy": 0.85,
                    "precision": 0.82,
                    "recall": 0.88,
                    "f1_score": 0.85
                },
                "feature_importance": {
                    "satisfaction": 0.35,
                    "price": 0.25,
                    "membership": 0.20,
                    "quantity": 0.15
                },
                "predictions": {
                    "churn_rate": 0.15,
                    "high_risk_customers": 500
                },
                "insights": [
                    "",
                    "",
                    " 3 "
                ]
            }
        
        elif analysis_type == "visualization":
            return {
                "type": "visualization",
                "charts": [
                    {
                        "type": "line",
                        "title": "",
                        "x": "date",
                        "y": "total",
                        "insight": ""
                    },
                    {
                        "type": "scatter",
                        "title": "-",
                        "x": "price",
                        "y": "quantity",
                        "insight": " 50-150 "
                    },
                    {
                        "type": "heatmap",
                        "title": "-",
                        "insight": ""
                    }
                ],
                "anomalies": [
                    {"date": "2024-02-14", "value": 2.5, "reason": ""},
                    {"date": "2024-11-11", "value": 3.8, "reason": ""}
                ],
                "insights": [
                    "",
                    " 2-3 ",
                    " 30%"
                ]
            }
        
        else:  # business
            return {
                "type": "business",
                "kpis": {
                    "GMV": 1250000,
                    "DAU": 5000,
                    "conversion_rate": 0.035,
                    "avg_order_value": 125.50,
                    "retention_rate": 0.65
                },
                "funnel": {
                    "visitors": 100000,
                    "browsers": 45000,
                    "cart_adders": 12000,
                    "purchasers": 3500,
                    "repeat_buyers": 1500
                },
                "user_segments": {
                    "high_value": {"count": 800, "avg_spend": 500},
                    "medium_value": {"count": 2500, "avg_spend": 150},
                    "low_value": {"count": 6700, "avg_spend": 50}
                },
                "recommendations": [
                    "",
                    " 70%",
                    " A/B "
                ]
            }
    
    async def _generate_report(
        self,
        task: Task,
        data_info: Dict,
        target: Optional[str],
        analysis: Dict
    ) -> str:
        """
        
        
        Args:
            task: 
            data_info: 
            target: 
            analysis: 
        
        Returns:
            
        """
        analysis_type = analysis.get("type", "unknown")
        strategy_name = ANALYSIS_STRATEGIES.get(analysis_type, ANALYSIS_STRATEGIES["statistical"])["name"]

        report = f"""# 数据分析报告

## 概览

- **数据文件**: {task.description}
- **数据规模**: {data_info['rows']} 行 × {data_info['columns']} 列
- **分析类型**: {strategy_name}
- **分析目标**: {target or '无'}
- **生成时间**: {time.strftime('%Y-%m-%d %H:%M:%S')}

## 数据结构

### 字段列表

共 {data_info['columns']} 个字段：
{chr(10).join(f'- {col}' for col in data_info['column_names'][:10])}

### 缺失值

{chr(10).join(f'- {col}: {count} ({count/data_info["rows"]*100:.1f}%)' for col, count in data_info['missing_values'].items())}

## 分析结果

### {strategy_name}

```json
{json.dumps(analysis, indent=2, ensure_ascii=False)}
```

## 关键洞察

{chr(10).join(f'{i+1}. {insight}' for i, insight in enumerate(analysis.get('insights', [])))}

## 建议

1. 关注高相关性变量，优化业务策略
2. 处理缺失值以提高数据质量
3. 对异常值进行进一步调查

---

**报告生成时间**: {time.strftime('%Y-%m-%d %H:%M:%S')}
**任务 ID**: {task.id}
**分支数量**: {len(task.branches)}
"""
        
        return report


async def main():
    """"""
    import argparse
    
    parser = argparse.ArgumentParser(description="")
    parser.add_argument("--file", required=True, help="CSV/Excel")
    parser.add_argument("--target", help="")
    parser.add_argument("--analysis", default="statistical",
                       choices=["statistical", "ml", "visualization", "business"],
                       help="")
    parser.add_argument("--output", help="")
    parser.add_argument("--db", default=str(Path.home() / "Desktop/kuakegongxxiang/Task Branch Optimization v2.0/data/analyzer.db"),
                       help="")
    
    args = parser.parse_args()
    
    # 
    data_dir = Path(args.db).parent
    data_dir.mkdir(parents=True, exist_ok=True)
    
    # 
    analyzer = DataAnalyzer(db_path=args.db)
    result = await analyzer.analyze(
        data_path=args.file,
        target=args.target,
        analysis_type=args.analysis,
        output_file=args.output
    )
    
    if not args.output:
        print("=" * 60)
        print(" ")
        print("=" * 60)
        print(result["report"])
        print()


if __name__ == "__main__":
    asyncio.run(main())
