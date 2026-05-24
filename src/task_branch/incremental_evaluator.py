"""


:
- 
- 
- 

: litellm, sqlite3 ()
"""

import json
import time
import sqlite3
from typing import List, Dict, Any, Optional
from datetime import datetime

from .models import (
    TaskBranch,
    EvaluationResult,
    EvaluationCriteria,
    EvaluationRecord
)
from .llm_config import get_default_model


class IncrementalEvaluator:
    """"""
    
    def __init__(
        self,
        db_path: str,
        llm_model: Optional[str] = None,
        weights: Optional[Dict[str, float]] = None
    ):
        """
        
        
        Args:
            db_path: SQLite 
            llm_model: LLM None 
            weights: : correctness=0.4, completeness=0.3, efficiency=0.2, maintainability=0.1
        """
        self.db_path = db_path
        self.llm_model = llm_model or get_default_model()
        self.weights = weights or {
            "correctness": 0.4,
            "completeness": 0.3,
            "efficiency": 0.2,
            "maintainability": 0.1
        }
        self._init_db()
    
    def _init_db(self):
        """"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        #  branch_evaluations 
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS branch_evaluations (
                id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                branch_id TEXT NOT NULL,
                score REAL NOT NULL,
                confidence REAL NOT NULL,
                reasoning TEXT,
                milestones TEXT,
                execution_time INTEGER,
                cost REAL,
                tokens INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 
        try:
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_evaluations_task ON branch_evaluations(task_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_evaluations_score ON branch_evaluations(score DESC)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_evaluations_created ON branch_evaluations(created_at DESC)")
        except:
            pass  # 
        
        conn.commit()
        conn.close()
    
    async def evaluate_milestone(
        self, 
        branch: TaskBranch,
        milestone: Dict
    ) -> EvaluationResult:
        """
        
        
        :
        1.  LLM 
        2. 
        3. 
        
        Args:
            branch: 
            milestone:  name, artifact 
            
        Returns:
            EvaluationResult: 
        """
        # 1.  LLM 
        prompt = self._build_evaluation_prompt(branch, milestone)
        
        import litellm
        
        try:
            response = await litellm.acompletion(
                model=self.llm_model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                max_tokens=1024,
                temperature=0.3
            )
            
            result = json.loads(response.choices[0].message.content)
            
            # 2. 
            criteria = EvaluationCriteria(
                correctness=result.get("correctness", 0.0),
                completeness=result.get("completeness", 0.0),
                efficiency=result.get("efficiency", 0.0),
                maintainability=result.get("maintainability", 0.0)
            )
            
            score = criteria.calculate_score(self.weights)
            
            # 3. 
            should_stop = await self._should_early_stop(branch, score)
            
            # 4. 
            evaluation = EvaluationResult(
                score=score,
                confidence=0.8,  # 
                reasoning=result.get("reasoning", ""),
                milestones=[{**milestone, "score": score}],
                should_stop=should_stop
            )
            
            # 5. 
            await self.save_evaluation(branch, evaluation, milestone)
            
            # 6. 
            branch.evaluation_history.append(evaluation)
            branch.evaluation = evaluation
            
            return evaluation
            
        except Exception as e:
            print(f" LLM : {e}")
            
            # 
            return EvaluationResult(
                score=5.0,  # 
                confidence=0.5,
                reasoning=f"LLM : {str(e)}",
                milestones=[{**milestone, "score": 5.0}],
                should_stop=False
            )
    
    async def _should_early_stop(self, branch: TaskBranch, current_score: float) -> bool:
        """
        
        
        :
        1.  3 
        2. < 3.0
        
        Args:
            branch: 
            current_score: 
            
        Returns:
            bool: 
        """
        # 1. 
        if len(branch.evaluation_history) >= 3:
            recent_scores = [h.score for h in branch.evaluation_history[-3:]]
            print(f"  3 : {recent_scores}")
            
            #  3   
            if all(recent_scores[i] > recent_scores[i+1] for i in range(len(recent_scores)-1)):
                print(f" :  {recent_scores}")
                return True
        
        # 2. 
        if current_score < 3.0:
            print(f" :  {current_score:.1f} < 3.0")
            return True
        
        return False
    
    async def save_evaluation(
        self, 
        branch: TaskBranch,
        evaluation: EvaluationResult,
        milestone: Optional[Dict] = None
    ):
        """
        
        
        Args:
            branch: 
            evaluation: 
            milestone: 
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        #  ID
        eval_id = f"eval_{int(time.time() * 1000)}"
        
        # 
        milestones_data = json.dumps(evaluation.milestones, ensure_ascii=False)
        
        # 
        cursor.execute("""
            INSERT INTO branch_evaluations
            (id, task_id, branch_id, score, confidence, reasoning, milestones, execution_time, cost, tokens, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            eval_id,
            branch.task_id,
            branch.id,
            evaluation.score,
            evaluation.confidence,
            evaluation.reasoning,
            milestones_data,
            milestone.get("execution_time") if milestone else None,
            branch.cost,
            branch.total_tokens,
            datetime.now().isoformat()
        ))
        
        conn.commit()
        conn.close()
        
        print(f" : {eval_id} (: {evaluation.score:.1f})")
    
    def _build_evaluation_prompt(self, branch: TaskBranch, milestone: Dict) -> str:
        """
        
        
        Args:
            branch: 
            milestone: 
            
        Returns:
            str: 
        """
        # 
        artifact = milestone.get("artifact", "")
        if isinstance(artifact, dict):
            artifact_str = json.dumps(artifact, ensure_ascii=False, indent=2)
        else:
            artifact_str = str(artifact)
        
        # 
        if len(artifact_str) > 2000:
            artifact_str = artifact_str[:2000] + "...()"
        
        prompt = f""" Task Branch 

## 

****: {branch.task_description}

** ID**: {branch.id}
****: {branch.depth}

## 

****: {milestone.get('name', '')}
****: {milestone.get('description', '')}

## 

```json
{artifact_str}
```

## 

 (0-10 ):

1. ** (correctness)**: 
2. ** (completeness)**: 
3. ** (efficiency)**: 
4. ** (maintainability)**: /

## 

 JSON:
```json
{{
  "correctness": <0-10>,
  "completeness": <0-10>,
  "efficiency": <0-10>,
  "maintainability": <0-10>,
  "reasoning": "<>"
}}
```

## 

1. 
2.  < 5.0
3. reasoning  50 
4. 0  10

:
"""
        
        return prompt
    
    async def evaluate_final(
        self,
        branch: TaskBranch
    ) -> EvaluationResult:
        """
        
        
        Args:
            branch: 
            
        Returns:
            EvaluationResult: 
        """
        # 
        prompt = f""" Task Branch 

## 

****: {branch.task_description}

** ID**: {branch.id}
****: {branch.depth}

## 

{json.dumps(branch.artifacts, ensure_ascii=False, indent=2)[:3000]}

## 

 (0-10 ):

1. ** (correctness)**: 
2. ** (completeness)**: 
3. ** (efficiency)**: 
4. ** (maintainability)**: /

## 

 JSON:
```json
{{
  "correctness": <0-10>,
  "completeness": <0-10>,
  "efficiency": <0-10>,
  "maintainability": <0-10>,
  "reasoning": "<>",
  "should_merge": <true|false>
}}
```

## 

1. 
2. should_merge = false
3. reasoning  100 

:
"""
        
        import litellm
        
        try:
            response = await litellm.acompletion(
                model=self.llm_model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                max_tokens=2048,
                temperature=0.3
            )
            
            result = json.loads(response.choices[0].message.content)
            
            # 
            criteria = EvaluationCriteria(
                correctness=result.get("correctness", 0.0),
                completeness=result.get("completeness", 0.0),
                efficiency=result.get("efficiency", 0.0),
                maintainability=result.get("maintainability", 0.0)
            )
            
            score = criteria.calculate_score(self.weights)
            
            evaluation = EvaluationResult(
                score=score,
                confidence=0.9,  # 
                reasoning=result.get("reasoning", ""),
                milestones=[],
                should_stop=not result.get("should_merge", True)
            )
            
            # 
            await self.save_evaluation(branch, evaluation)
            
            return evaluation
            
        except Exception as e:
            print(f" : {e}")
            
            # 
            return EvaluationResult(
                score=5.0,
                confidence=0.5,
                reasoning=f": {str(e)}",
                milestones=[],
                should_stop=False
            )
    
    def get_evaluation_history(self, branch_id: str) -> List[EvaluationRecord]:
        """
        
        
        Args:
            branch_id:  ID
            
        Returns:
            List[EvaluationRecord]: 
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM branch_evaluations
            WHERE branch_id = ?
            ORDER BY created_at ASC
        """, (branch_id,))
        
        records = []
        for row in cursor.fetchall():
            records.append(EvaluationRecord(
                id=row[0],
                task_id=row[1],
                branch_id=row[2],
                score=row[3],
                confidence=row[4],
                reasoning=row[5],
                milestones=json.loads(row[6]) if row[6] else [],
                execution_time=row[7],
                cost=row[8],
                tokens=row[9],
                created_at=row[10]
            ))
        
        conn.close()
        
        return records
