"""
 - 

API 


    # 
    python examples/doc_generator.py --code path/to/code.py --output README.md
    
    # 
    python examples/doc_generator.py --topic "FastAPI " --output tutorial.md
    
    # 
    python examples/doc_generator.py --topic "API " --type technical --output api.md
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
    generate_id
)

from task_branch.adaptive_fork_policy import AdaptiveForkPolicy
from task_branch.context_manager import ContextManager
from task_branch.incremental_evaluator import IncrementalEvaluator
from task_branch.smart_merger import SmartMerger
from task_branch.llm_config import get_default_model


# 
DOCUMENT_TYPES = {
    "technical": {
        "name": "",
        "description": "",
        "focus": ["", "API", "", ""],
        "system_prompt": """
1. 
2. API 
3. 
4. 

 Markdown """
    },
    "user_guide": {
        "name": "",
        "description": "",
        "focus": ["", "", "", ""],
        "system_prompt": """
1. 
2. 
3. 
4. 

"""
    },
    "api": {
        "name": "API ",
        "description": "REST API ",
        "focus": ["", "", "", ""],
        "system_prompt": """ API 
1. API 
2. QueryBodyHeader
3. 
4. 

 OpenAPI/Swagger  JSON """
    },
    "tutorial": {
        "name": "",
        "description": "",
        "focus": ["", "", "", ""],
        "system_prompt": """
1. 
2. 
3. 
4. 

"""
    }
}


class DocumentGenerator:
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
    
    async def generate(
        self,
        topic: str,
        doc_type: str = "technical",
        context: Optional[str] = None,
        output_file: Optional[str] = None
    ) -> Dict:
        """
        
        
        Args:
            topic: 
            doc_type: technical/user_guide/api/tutorial
            context: 
            output_file: 
        
        Returns:
            
        """
        print("=" * 60)
        print(" ")
        print("=" * 60)
        print()
        
        # 1. 
        task_id = generate_id("task_")
        
        doc_config = DOCUMENT_TYPES.get(doc_type, DOCUMENT_TYPES["technical"])
        
        task = Task(
            id=task_id,
            description=f"{topic}",
            task_type="document_generation",
            status=TaskStatus.RUNNING
        )
        
        print(f" : {task.description}")
        print(f" : {doc_config['name']}")
        print(f" : {self.model}")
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
                private={
                    "topic": topic,
                    "doc_type": doc_type,
                    "context": context
                }
            )
        )
        
        task.branches.append(main_branch)
        task.main_branch_id = main_branch.id
        
        # 3. 
        print("=" * 60)
        print(" ")
        print("=" * 60)
        print()
        
        initial_doc = await self._generate_document(
            topic,
            doc_type,
            doc_config,
            context
        )
        
        # 
        eval_result = await self.evaluator.evaluate_milestone(
            main_branch,
            {
                "name": "",
                "description": f"{doc_config['name']} - ",
                "artifact": {
                    "type": "document",
                    "content": initial_doc,
                    "doc_type": doc_type,
                    "topic": topic
                }
            }
        )
        
        main_branch.artifacts.append({
            "type": "document",
            "content": initial_doc,
            "doc_type": doc_type
        })
        main_branch.evaluation = eval_result
        main_branch.evaluation_history.append(eval_result)
        
        print(f": {eval_result.score:.1f} / 10.0")
        print(f": {eval_result.confidence:.2f}")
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
            
            # 
            for type_key, type_config in list(DOCUMENT_TYPES.items())[:4]:
                print(f" : {type_config['name']}")
                print("-" * 60)
                
                # 
                branch = TaskBranch(
                    id=generate_id("branch_"),
                    task_id=task_id,
                    parent_branch_id=main_branch.id,
                    depth=1,
                    status=BranchStatus.ACTIVE,
                    task_description=f"{task.description} - {type_config['name']}",
                    context=ContextSnapshot(
                        private={
                            "doc_type": type_key,
                            "focus": type_config["focus"]
                        }
                    )
                )
                
                # 
                doc = await self._generate_document(
                    topic,
                    type_key,
                    type_config,
                    context
                )
                
                # 
                eval_result = await self.evaluator.evaluate_milestone(
                    branch,
                    {
                        "name": f"{type_config['name']}",
                        "description": type_config['description'],
                        "artifact": {
                            "type": "document",
                            "content": doc,
                            "doc_type": type_key,
                            "topic": topic
                        }
                    }
                )
                
                branch.artifacts.append({
                    "type": "document",
                    "content": doc,
                    "doc_type": type_key
                })
                branch.evaluation = eval_result
                branch.evaluation_history.append(eval_result)
                
                task.branches.append(branch)
                branches_to_merge.append(branch)
                
                print(f" ")
                print(f"   : {eval_result.score:.1f} / 10.0")
                print(f"   : {len(doc)}")
                print()
        
        # 6. 
        print("=" * 60)
        print(" ")
        print("=" * 60)
        print()
        
        if len(branches_to_merge) > 1:
            # 
            best_branch = max(branches_to_merge, key=lambda b: b.evaluation.score if b.evaluation else 0)
            
            print(f" : {DOCUMENT_TYPES[best_branch.artifacts[-1]['doc_type']]['name']}")
            print(f"   : {best_branch.evaluation.score:.1f} / 10.0")
            print()
            
            final_doc = best_branch.artifacts[-1]["content"]
            task.final_artifact = {
                "type": "document",
                "content": final_doc,
                "doc_type": best_branch.artifacts[-1]["doc_type"]
            }
            task.merged_branch_ids = [b.id for b in branches_to_merge]
        else:
            task.final_artifact = main_branch.artifacts[-1] if main_branch.artifacts else None
            task.merged_branch_ids = [main_branch.id]
            
            final_doc = initial_doc
            print(" ")
            print()
        
        # 7. 
        task.status = TaskStatus.COMPLETED
        task.completed_at = time.time()
        
        # 8. 
        if output_file:
            output_path = Path(output_file)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(final_doc)
            
            print(f" : {output_path.absolute()}")
            print()
        
        # 9. 
        print("=" * 60)
        print(" ")
        print("=" * 60)
        print()
        
        resolved_doc_type = (
            task.final_artifact.get("doc_type", doc_type)
            if task.final_artifact
            else doc_type
        )
        doc_label = DOCUMENT_TYPES.get(resolved_doc_type, DOCUMENT_TYPES["technical"])["name"]

        print(" 生成摘要")
        print("-" * 60)
        print(f"主题: {topic}")
        print(f"文档类型: {doc_label}")
        print(f"字数: {len(final_doc)}")
        print(f"分支数量: {len(task.branches)}")
        print(f"最终评分: {best_branch.evaluation.score:.1f} / 10.0" if len(branches_to_merge) > 1 else "最终评分: N/A")
        print()
        
        return {
            "task_id": task.id,
            "topic": topic,
            "doc_type": resolved_doc_type,
            "content": final_doc,
            "word_count": len(final_doc),
            "branches": len(task.branches),
            "output_file": str(output_path.absolute()) if output_file else None
        }
    
    async def _generate_document(
        self,
        topic: str,
        doc_type: str,
        doc_config: Dict,
        context: Optional[str] = None
    ) -> str:
        """
         LLM 
        
        Args:
            topic: 
            doc_type: 
            doc_config: 
            context: 
        
        Returns:
            
        """
        #  LLM
        # 
        
        if doc_type == "technical":
            return f"""# {topic} - 

## 

{topic} //

## 

### 

```

       

       

   API     

       

    

       

    

```

### 

1. ** A**: ...
2. ** B**: ...
3. ** C**: ...

## API 

### GET /api/resource



****:
- `page` (int): 
- `size` (int): 

****:
```json
{{
  "data": [...],
  "total": 100
}}
```

## 

1. 
2. 
3. 

## 

1.  SOLID 
2. 
3. 

---

****: {time.strftime('%Y-%m-%d %H:%M:%S')}
****: {doc_config['name']}
"""
        
        elif doc_type == "user_guide":
            return f"""# {topic} - 

## 

 {topic}

### 

1. 
2. 
3. 

### 

1. 
2. 
3. 

## 

###  1

...

****:
1. 
2. 
3. 

###  2

...

## 

**Q: **

A: ""

**Q: **

A:  ChromeFirefoxSafariEdge

---

****: {time.strftime('%Y-%m-%d %H:%M:%S')}
****: {doc_config['name']}
"""
        
        elif doc_type == "api":
            return f"""# {topic} - API 

## API 

### 1. 

#### POST /api/users



****:
```
Content-Type: application/json
Authorization: Bearer <token>
```

****:
```json
{{
  "username": "string",
  "email": "string",
  "password": "string"
}}
```

****:
```json
{{
  "id": "string",
  "username": "string",
  "email": "string",
  "created_at": "2024-01-01T00:00:00Z"
}}
```

****:
- `400`: 
- `409`: 

---

#### GET /api/users/:id



****:
- `id` (path):  ID

****: 

---

### 2. 

#### GET /api/resources



****:
- `page` (int):  1
- `size` (int):  20

****:
```json
{{
  "data": [...],
  "pagination": {{
    "page": 1,
    "size": 20,
    "total": 100
  }}
}}
```

---

****: {time.strftime('%Y-%m-%d %H:%M:%S')}
****: {doc_config['name']}
"""
        
        else:  # tutorial
            return f"""# {topic} - 

## 


- 
- Python  JavaScript 
- 

## 

### 

```bash
pip install {topic.lower().replace(' ', '-')}
```

### 

```python
import {topic.lower().replace(' ', '_')}
print({topic.lower().replace(' ', '_')}.__version__)
```

## 

###  {topic}

{topic} ...

### 

1. ** A**: ...
2. ** B**: ...

### 



```python
# main.py
from {topic.lower().replace(' ', '_')} import App

app = App()
app.run()
```


```bash
python main.py
```

## 



---

****: {time.strftime('%Y-%m-%d %H:%M:%S')}
****: {doc_config['name']}
"""


async def main():
    """"""
    import argparse
    
    parser = argparse.ArgumentParser(description="")
    parser.add_argument("--topic", required=True, help="")
    parser.add_argument("--type", default="technical", 
                       choices=["technical", "user_guide", "api", "tutorial"],
                       help="")
    parser.add_argument("--code", help="")
    parser.add_argument("--context", help="")
    parser.add_argument("--output", help="")
    parser.add_argument("--db", default=str(Path.home() / "Desktop/kuakegongxxiang/Task Branch Optimization v2.0/data/docgen.db"),
                       help="")
    
    args = parser.parse_args()
    
    # 
    context = args.context
    if args.code:
        with open(args.code, 'r', encoding='utf-8') as f:
            code_context = f.read()
            context = f"{context}\n\n\n{code_context}" if context else code_context
    
    # 
    data_dir = Path(args.db).parent
    data_dir.mkdir(parents=True, exist_ok=True)
    
    # 
    generator = DocumentGenerator(db_path=args.db)
    result = await generator.generate(
        topic=args.topic,
        doc_type=args.type,
        context=context,
        output_file=args.output
    )
    
    print("=" * 60)
    print(" ")
    print("=" * 60)
    print(result["content"])
    print()


if __name__ == "__main__":
    asyncio.run(main())
