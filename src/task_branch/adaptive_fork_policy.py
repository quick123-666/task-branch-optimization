"""


:
- 
-  3-5 
-  3 
- token
- OpenAIClaudeDeepSeekQwenOllama

: litellm, pydantic
"""

import json
import os
import time
from typing import Optional, Dict, Any
from datetime import datetime

from .models import (
    TaskBranch,
    ForkDecision,
    ForkReason,
    Budget
)
from .llm_config import get_default_model


class AdaptiveForkPolicy:
    """"""
    
    def __init__(
        self,
        max_depth: int = 3,
        max_branches: int = 5,
        llm_model: Optional[str] = None,
        budget: Optional[Budget] = None
    ):
        """
        
        
        Args:
            max_depth:  3 
            max_branches:  5 
            llm_model: LLM None 
                       - openai/gpt-4o, openai/gpt-4o-mini
                       - anthropic/claude-sonnet-4-20250514
                       - deepseek/deepseek-chat
                       - openai/qwen-plus ()
                       - ollama/llama3, ollama/qwen2
                       
            budget: 
        """
        self.max_depth = max_depth
        self.max_branches = max_branches
        self.llm_model = llm_model or get_default_model()
        self.default_budget = budget
    
    async def should_fork(self, branch: TaskBranch) -> ForkDecision:
        """
        
        
        :
        1.   
        2.   
        3.   
        4. LLM    LLM 
        
        Args:
            branch: 
            
        Returns:
            ForkDecision: 
        """
        # 0. 
        if branch.evaluation is None:
            return ForkDecision(
                should_fork=False,
                reason="no_evaluation",
                max_branches=0,
                confidence=0.5
            )
        
        # 1. 深度限制（max_depth <= 0 表示 Git 式无限分叉）
        if self.max_depth > 0 and branch.depth >= self.max_depth:
            return ForkDecision(
                should_fork=False,
                reason=ForkReason.MAX_DEPTH_REACHED.value,
                max_branches=0,
                confidence=1.0
            )
        
        # 2. 
        if self._is_budget_exceeded(branch):
            return ForkDecision(
                should_fork=False,
                reason=ForkReason.BUDGET_EXCEEDED.value,
                max_branches=0,
                confidence=1.0
            )
        
        # 3. 
        if branch.evaluation.confidence >= 0.7:
            return ForkDecision(
                should_fork=False,
                reason=ForkReason.CONFIDENCE_HIGH.value,
                max_branches=0,
                confidence=branch.evaluation.confidence
            )
        
        # 4. LLM 
        try:
            decision = await self._llm_decide(branch)
            return decision
        except Exception as e:
            # LLM 
            print(f" LLM : {e}")
            return ForkDecision(
                should_fork=False,
                reason="llm_error",
                max_branches=0,
                confidence=0.5
            )
    
    def _is_budget_exceeded(self, branch: TaskBranch) -> bool:
        """
        
        
        :
        1. 
        2. Token 
        3. 
        
        Args:
            branch: 
            
        Returns:
            bool: 
        """
        budget = branch.budget or self.default_budget
        if budget is None:
            return False  # 
        
        # 1. 
        if budget.cost_limit and branch.cost > budget.cost_limit:
            print(f" : {branch.cost:.2f} > {budget.cost_limit:.2f}")
            return True
        
        # 2. Token 
        if budget.token_limit and branch.total_tokens > budget.token_limit:
            print(f" Token : {branch.total_tokens} > {budget.token_limit}")
            return True
        
        # 3. 
        if budget.time_limit:
            elapsed_time = time.time() - branch.start_time
            if elapsed_time > budget.time_limit:
                print(f" : {elapsed_time:.0f}s > {budget.time_limit}s")
                return True
        
        return False
    
    async def _llm_decide(self, branch: TaskBranch) -> ForkDecision:
        """
         LLM 
        
        Args:
            branch: 
            
        Returns:
            ForkDecision: 
        """
        import litellm
        
        # 
        prompt = self._build_decision_prompt(branch)
        
        #  LLM
        try:
            import litellm
            response = await litellm.acompletion(
                model=self.llm_model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                max_tokens=512,
                temperature=0.3  # 
            )
            
            # 
            result = json.loads(response.choices[0].message.content)
            
            # 
            should_fork = result.get("decision") == "A"
            reason = result.get("reason", "llm_decision")
            confidence = result.get("confidence", 0.8)
            
            return ForkDecision(
                should_fork=should_fork,
                reason=reason,
                max_branches=self.max_branches if should_fork else 0,
                confidence=confidence
            )
            
        except Exception as e:
            print(f" LLM : {e}")
            return ForkDecision(
                should_fork=False,
                reason="llm_error",
                max_branches=0,
                confidence=0.5
            )
    
    def _build_decision_prompt(self, branch: TaskBranch) -> str:
        """
        
        
        Args:
            branch: 
            
        Returns:
            str: 
        """
        # 
        completed_steps = len([s for s in branch.steps if s.get("status") == "completed"])
        
        # 
        eval_history = ""
        if branch.evaluation_history:
            recent_evals = branch.evaluation_history[-3:]
            eval_history = " 3 :\n"
            for i, eval in enumerate(recent_evals, 1):
                eval_history += f"  {i}. : {eval.score:.1f}, : {eval.confidence:.2f}\n"
        
        prompt = f""" Task Branch 

## 

****: {branch.task_description}

****: {branch.depth} / {self.max_depth}
****: {completed_steps} 
****: {branch.evaluation.confidence:.2f}

****:
- : ${branch.cost:.4f}
- Token: {branch.total_tokens}
- : {time.time() - branch.start_time:.0f}s

{eval_history}

## 

**A.  ()**
  - : 
  - : 
  - :  Token 

**B.  ()**
  - : 
  - : 
  - : 

## 

 JSON:
```json
{{
  "decision": "A" | "B",
  "reason": "<>",
  "confidence": <0-1 >
}}
```

## 

1.  >= {self.max_depth} B
2.  80% B
3.  >= 0.7 B
4. 
   -   A
   -   B
5. 0=1=

:
"""
        return prompt
    
    def update_config(
        self,
        max_depth: Optional[int] = None,
        max_branches: Optional[int] = None,
        llm_model: Optional[str] = None
    ):
        """
        
        
        Args:
            max_depth: 
            max_branches: 
            llm_model:  LLM 
        """
        if max_depth is not None:
            self.max_depth = max_depth
            print(f"  max_depth: {max_depth}")
        
        if max_branches is not None:
            self.max_branches = max_branches
            print(f"  max_branches: {max_branches}")
        
        if llm_model is not None:
            self.llm_model = llm_model
            print(f"  llm_model: {llm_model}")
    
    def get_config(self) -> Dict[str, Any]:
        """
        
        
        Returns:
            Dict: 
        """
        return {
            "max_depth": self.max_depth,
            "max_branches": self.max_branches,
            "llm_model": self.llm_model
        }
