"""


:
- 
- LLM 
-  + LLM 

: litellm, sqlite3 ()
"""

import json
import time
import sqlite3
from typing import List, Dict, Any, Optional
from enum import Enum

from .models import (
    TaskBranch,
    MergeRecord,
    MergeStrategy,
    EvaluationResult
)
from .llm_config import get_default_model


class SmartMerger:
    """"""
    
    def __init__(
        self,
        db_path: str,
        llm_model: Optional[str] = None
    ):
        """
        
        
        Args:
            db_path: SQLite 
            llm_model: LLM None 
        """
        self.db_path = db_path
        self.llm_model = llm_model or get_default_model()
        self._init_db()
    
    def _init_db(self):
        """"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        #  branch_merges 
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS branch_merges (
                id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                merged_branch_ids TEXT NOT NULL,
                merge_strategy TEXT NOT NULL,
                final_artifact TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        conn.commit()
        conn.close()
    
    async def merge_branches(
        self, 
        branches: List[TaskBranch],
        strategy: str = "partial"
    ) -> Dict:
        """
        
        
        Args:
            branches: 
            strategy:  ('best' | 'partial' | 'fusion')
            
        Returns:
            Dict: 
        """
        if not branches:
            raise ValueError("")
        
        # 
        if strategy not in ["best", "partial", "fusion"]:
            raise ValueError(f": {strategy}")
        
        # 
        if strategy == "best":
            return await self._merge_best(branches)
        elif strategy == "partial":
            return await self._merge_partial(branches)
        elif strategy == "fusion":
            return await self._merge_fusion(branches)
    
    async def _merge_best(self, branches: List[TaskBranch]) -> Dict:
        """
         1: 
        
        Args:
            branches: 
            
        Returns:
            Dict: 
        """
        # 1. 
        best_branch = max(
            branches,
            key=lambda b: b.evaluation.score if b.evaluation else 0.0
        )
        
        # 2. 
        final_artifact = None
        if best_branch.artifacts:
            # 
            final_artifact = best_branch.artifacts[-1]
        
        # 3. 
        result = {
            "strategy": "best",
            "merged_artifact": final_artifact,
            "merged_branch_id": best_branch.id,
            "score": best_branch.evaluation.score if best_branch.evaluation else 0.0,
            "explanation": f" {best_branch.id} (: {best_branch.evaluation.score if best_branch.evaluation else 0.0:.1f})"
        }
        
        # 4. 
        await self._save_merge_record(
            task_id=best_branch.task_id,
            merged_branch_ids=[b.id for b in branches],
            strategy="best",
            final_artifact=final_artifact,
            explanation=result["explanation"]
        )
        
        return result
    
    async def _merge_partial(self, branches: List[TaskBranch]) -> Dict:
        """
         2: 
        
        Args:
            branches: 
            
        Returns:
            Dict: 
        """
        # 1. 
        best_parts = []
        for branch in branches:
            part = await self._extract_best_part(branch)
            if part:
                best_parts.append(part)
        
        if not best_parts:
            raise ValueError("")
        
        # 2. LLM 
        prompt = self._build_merge_prompt(best_parts, "partial")
        
        import litellm
        
        try:
            response = await litellm.acompletion(
                model=self.llm_model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                max_tokens=4096,
                temperature=0.3
            )
            
            result = json.loads(response.choices[0].message.content)
            
            # 3. 
            merged = {
                "strategy": "partial",
                "merged_artifact": result.get("merged_artifact", ""),
                "explanation": result.get("explanation", ""),
                "score": sum(b.evaluation.score if b.evaluation else 0.0 for b in branches) / len(branches),
                "extracted_parts": best_parts
            }
            
            # 4. 
            await self._save_merge_record(
                task_id=branches[0].task_id,
                merged_branch_ids=[b.id for b in branches],
                strategy="partial",
                final_artifact=merged["merged_artifact"],
                explanation=merged["explanation"]
            )
            
            return merged
            
        except Exception as e:
            print(f" LLM : {e}")
            
            # 
            default_artifact = "\n\n---\n\n".join([
                p.get("artifact", "") for p in best_parts
            ])
            
            return {
                "strategy": "partial",
                "merged_artifact": default_artifact,
                "explanation": f"LLM : {str(e)}",
                "score": sum(b.evaluation.score if b.evaluation else 0.0 for b in branches) / len(branches),
                "extracted_parts": best_parts
            }
    
    async def _merge_fusion(self, branches: List[TaskBranch]) -> Dict:
        """
         3: LLM 
        
        Args:
            branches: 
            
        Returns:
            Dict: 
        """
        # 1. 
        all_artifacts = []
        for branch in branches:
            all_artifacts.extend(branch.artifacts)
        
        if not all_artifacts:
            raise ValueError("")
        
        # 2. LLM 
        prompt = self._build_merge_prompt(all_artifacts, "fusion")
        
        import litellm
        
        try:
            response = await litellm.acompletion(
                model=self.llm_model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                max_tokens=8192,
                temperature=0.3
            )
            
            result = json.loads(response.choices[0].message.content)
            
            # 3. 
            merged = {
                "strategy": "fusion",
                "merged_artifact": result.get("merged_artifact", ""),
                "explanation": result.get("explanation", ""),
                "extracted_advantages": result.get("extracted_advantages", []),
                "score": sum(b.evaluation.score if b.evaluation else 0.0 for b in branches) / len(branches)
            }
            
            # 4. 
            await self._save_merge_record(
                task_id=branches[0].task_id,
                merged_branch_ids=[b.id for b in branches],
                strategy="fusion",
                final_artifact=merged["merged_artifact"],
                explanation=merged["explanation"]
            )
            
            return merged
            
        except Exception as e:
            print(f" LLM : {e}")
            
            # 
            default_artifact = all_artifacts[0] if all_artifacts else ""
            
            return {
                "strategy": "fusion",
                "merged_artifact": default_artifact,
                "explanation": f"LLM : {str(e)}",
                "extracted_advantages": [],
                "score": branches[0].evaluation.score if branches[0].evaluation else 0.0
            }
    
    async def _extract_best_part(self, branch: TaskBranch) -> Optional[Dict]:
        """
        
        
        Args:
            branch: 
            
        Returns:
            Optional[Dict]:  None
        """
        if not branch.artifacts:
            return None
        
        # 
        best_artifact = max(
            branch.artifacts,
            key=lambda a: a.get("score", 0.0)
        )
        
        return {
            "branch_id": branch.id,
            "score": branch.evaluation.score if branch.evaluation else 0.0,
            "artifact": best_artifact
        }
    
    def _build_merge_prompt(self, artifacts: List[Dict], strategy: str) -> str:
        """
        
        
        Args:
            artifacts: 
            strategy: 
            
        Returns:
            str: 
        """
        # 
        artifacts_str = json.dumps(artifacts, ensure_ascii=False, indent=2)
        
        # 
        if len(artifacts_str) > 10000:
            artifacts_str = artifacts_str[:10000] + "\n...()"
        
        if strategy == "partial":
            prompt = f""" Task Branch 

## 



```json
{artifacts_str}
```

## 

1. 
2. 
3. 
4.  Markdown 

## 

 JSON:
```json
{{
  "merged_artifact": "<Markdown >",
  "explanation": "<>"
}}
```

## :
"""
        else:  # fusion
            prompt = f""" Task Branch 

## 



```json
{artifacts_str}
```

## 

1. 
2. 
3. 
4.  Markdown 

## 

 JSON:
```json
{{
  "merged_artifact": "<Markdown >",
  "explanation": "<>",
  "extracted_advantages": ["1", "2", ...]
}}
```

## :
"""
        
        return prompt
    
    async def _save_merge_record(
        self,
        task_id: str,
        merged_branch_ids: List[str],
        strategy: str,
        final_artifact: Any,
        explanation: str
    ):
        """
        
        
        Args:
            task_id:  ID
            merged_branch_ids:  ID 
            strategy: 
            final_artifact: 
            explanation: 
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        #  ID
        merge_id = f"merge_{int(time.time() * 1000)}"
        
        # 
        merged_branch_ids_json = json.dumps(merged_branch_ids)
        
        if isinstance(final_artifact, dict):
            final_artifact_json = json.dumps(final_artifact, ensure_ascii=False)
        else:
            final_artifact_json = str(final_artifact)
        
        # 
        cursor.execute("""
            INSERT INTO branch_merges
            (id, task_id, merged_branch_ids, merge_strategy, final_artifact, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            merge_id,
            task_id,
            merged_branch_ids_json,
            strategy,
            final_artifact_json,
            time.strftime("%Y-%m-%d %H:%M:%S")
        ))
        
        conn.commit()
        conn.close()
        
        print(f" : {merge_id} (: {strategy})")
    
    async def get_merge_history(self, task_id: str) -> List[Dict]:
        """
        
        
        Args:
            task_id:  ID
            
        Returns:
            List[Dict]: 
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM branch_merges
            WHERE task_id = ?
            ORDER BY created_at DESC
        """, (task_id,))
        
        records = []
        for row in cursor.fetchall():
            records.append({
                "id": row[0],
                "task_id": row[1],
                "merged_branch_ids": json.loads(row[2]),
                "merge_strategy": row[3],
                "final_artifact": json.loads(row[4]) if row[4].startswith("{") else row[4],
                "created_at": row[5]
            })
        
        conn.close()
        
        return records
