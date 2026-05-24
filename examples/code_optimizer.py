"""
 - 




    # 
    python examples/code_optimizer.py --file path/to/code.py
    
    # 
    python examples/code_optimizer.py --code "def slow_function(): ..."
    
    # 
    python examples/code_optimizer.py --file code.py --target performance
"""

import sys
import os
import asyncio
import time
from pathlib import Path
from typing import Optional, Dict, List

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
    Budget,
    generate_id
)

from task_branch.adaptive_fork_policy import AdaptiveForkPolicy
from task_branch.context_manager import ContextManager
from task_branch.incremental_evaluator import IncrementalEvaluator
from task_branch.smart_merger import SmartMerger
from task_branch.llm_config import get_default_model


# 
OPTIMIZATION_STRATEGIES = {
    "performance": {
        "name": "",
        "description": "",
        "focus": ["", "", "", ""],
        "system_prompt": """
1. O(n)  O(n log n)
2. 
3. LRU cachememoization
4. 

"""
    },
    "readability": {
        "name": "",
        "description": "",
        "focus": ["", "", "", ""],
        "system_prompt": """
1. 
2. 
3. why not what
4. docstringtype hints

"""
    },
    "security": {
        "name": "",
        "description": "",
        "focus": ["", "SQL", "XSS", ""],
        "system_prompt": """
1. 
2. SQLXSS
3. 
4. JWTOAuthRBAC

"""
    }
}


class CodeOptimizer:
    """ - """
    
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
            max_branches=3,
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
    
    async def optimize(
        self,
        code: str,
        target: str = "performance",
        language: str = "python"
    ) -> Dict:
        """
        
        
        Args:
            code: 
            target: performance/readability/security
            language: 
        
        Returns:
            
        """
        print("=" * 60)
        print("[] ")
        print("=" * 60)
        print()
        
        # 1. 
        task_id = generate_id("task_")
        
        strategy = OPTIMIZATION_STRATEGIES.get(target, OPTIMIZATION_STRATEGIES["performance"])
        
        task = Task(
            id=task_id,
            description=f"{strategy['name']}",
            task_type="code_optimization",
            status=TaskStatus.RUNNING
        )
        
        print(f"[] {task.description}")
        print(f"[] : {strategy['name']}")
        print(f"[] {self.model}")
        print()
        
        # 2. 
        main_branch = TaskBranch(
            id=generate_id("branch_"),
            task_id=task_id,
            parent_branch_id=None,
            depth=0,
            status=BranchStatus.ACTIVE,
            task_description=task.description,
            context=ContextSnapshot(
                private={"original_code": code, "language": language}
            )
        )
        
        task.branches.append(main_branch)
        task.main_branch_id = main_branch.id
        
        print(f" : {main_branch.id}")
        print()
        
        # 3. 
        print("=" * 60)
        print(" ")
        print("=" * 60)
        print()
        
        original_eval = await self.evaluator.evaluate_milestone(
            main_branch,
            {
                "name": "",
                "description": "",
                "artifact": {"type": "code", "content": code, "language": language}
            }
        )
        
        main_branch.evaluation = original_eval
        main_branch.evaluation_history.append(original_eval)
        
        print(f": {original_eval.score:.1f} / 10.0")
        print(f": {original_eval.confidence:.2f}")
        print(f": {original_eval.reasoning[:100]}...")
        print()
        
        # 4. 
        fork_decision = await self.fork_policy.should_fork(main_branch)
        
        print(f" : {'' if fork_decision.should_fork else ''}")
        print(f"   : {fork_decision.reason}")
        print()
        
        branches_to_merge = [main_branch]
        
        # 5. 
        if fork_decision.should_fork:
            print("=" * 60)
            print(" ")
            print("=" * 60)
            print()
            
            for strategy_key, strategy_config in list(OPTIMIZATION_STRATEGIES.items())[:3]:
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
                            "strategy": strategy_key,
                            "focus": strategy_config["focus"]
                        }
                    )
                )
                
                #  LLM
                optimized_code = await self._optimize_code(
                    code,
                    strategy_key,
                    strategy_config,
                    language
                )
                
                # 
                eval_result = await self.evaluator.evaluate_milestone(
                    branch,
                    {
                        "name": f"{strategy_config['name']}",
                        "description": strategy_config['description'],
                        "artifact": {
                            "type": "code",
                            "content": optimized_code,
                            "language": language,
                            "strategy": strategy_key
                        }
                    }
                )
                
                branch.artifacts.append({
                    "type": "code",
                    "content": optimized_code,
                    "language": language,
                    "strategy": strategy_key
                })
                branch.evaluation = eval_result
                branch.evaluation_history.append(eval_result)
                
                task.branches.append(branch)
                branches_to_merge.append(branch)
                
                print(f" ")
                print(f"   : {eval_result.score:.1f} / 10.0")
                print(f"   : {eval_result.confidence:.2f}")
                print()
        
        # 6. 
        print("=" * 60)
        print(" ")
        print("=" * 60)
        print()
        
        if len(branches_to_merge) > 1:
            merge_result = await self.merger.merge_branches(
                branches_to_merge,
                strategy="best"
            )
            
            print(f" ")
            print(f"   : {merge_result['strategy']}")
            print(f"   : {merge_result['score']:.1f} / 10.0")
            print(f"   : +{merge_result['score'] - original_eval.score:.1f}")
            print()
            
            task.final_artifact = merge_result["merged_artifact"]
            task.merged_branch_ids = [b.id for b in branches_to_merge]
            final_score = merge_result['score']
        else:
            task.final_artifact = main_branch.artifacts[-1] if main_branch.artifacts else None
            task.merged_branch_ids = [main_branch.id]
            
            print(" ")
            print()
            final_score = original_eval.score
        
        # 7. 
        task.status = TaskStatus.COMPLETED
        task.completed_at = time.time()
        
        # 8. 
        print("=" * 60)
        print(" ")
        print("=" * 60)
        print()
        
        print(" ")
        print("-" * 60)
        print(f": {original_eval.score:.1f} / 10.0")
        print(f": {final_score:.1f} / 10.0")
        print(f": +{final_score - original_eval.score:.1f}")
        print(f": {len(task.branches)}")
        print()
        
        return {
            "task_id": task.id,
            "original_code": code,
            "original_score": original_eval.score,
            "optimized_code": task.final_artifact.get("content") if task.final_artifact else code,
            "optimized_score": final_score,
            "improvement": final_score - original_eval.score,
            "branches": len(task.branches),
            "strategy": "best" if len(branches_to_merge) > 1 else "none"
        }
    
    async def _optimize_code(
        self,
        code: str,
        strategy: str,
        strategy_config: Dict,
        language: str
    ) -> str:
        """
         LLM 
        
        Args:
            code: 
            strategy: 
            strategy_config: 
            language: 
        
        Returns:
            
        """
        #  LLM
        # 
        
        if strategy == "performance":
            return f"""# 
# 

{code}

# 
# 1.  LRU 
# 2. 
# 3. 
"""
        elif strategy == "readability":
            return f"""# 
# 

{code}

# 
# 1. 
# 2. 
# 3. 
"""
        else:  # security
            return f"""# 
# 

{code}

# 
# 1. 
# 2. 
# 3. 
"""


async def main():
    """"""
    import argparse
    
    parser = argparse.ArgumentParser(description=" - ")
    parser.add_argument("--file", help="")
    parser.add_argument("--code", help="")
    parser.add_argument("--target", default="performance", 
                       choices=["performance", "readability", "security"],
                       help="")
    parser.add_argument("--language", default="python", help="")
    parser.add_argument("--db", default=str(Path.home() / "Desktop/kuakegongxxiang/Task Branch Optimization v2.0/data/optimizer.db"),
                       help="")
    
    args = parser.parse_args()
    
    # 
    if args.file:
        with open(args.file, 'r', encoding='utf-8') as f:
            code = f.read()
    elif args.code:
        code = args.code
    else:
        # 
        code = """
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
        print(" ")
        print()
    
    # 
    data_dir = Path(args.db).parent
    data_dir.mkdir(parents=True, exist_ok=True)
    
    # 
    optimizer = CodeOptimizer(db_path=args.db)
    result = await optimizer.optimize(code, args.target, args.language)
    
    print("=" * 60)
    print(" ")
    print("=" * 60)
    print(result["optimized_code"])
    print()


if __name__ == "__main__":
    asyncio.run(main())
