"""Skill 包管理：SKILL.md 规范 + 分支沉淀"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class SkillPackage:
    name: str
    description: str
    path: str
    source: str  # manual | generated | handler
    triggers: List[str] = field(default_factory=list)
    enabled: bool = True
    meta: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "path": self.path,
            "source": self.source,
            "triggers": self.triggers,
            "enabled": self.enabled,
            "meta": self.meta,
        }


def _slugify(text: str, max_len: int = 48) -> str:
    s = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", (text or "").strip().lower())
    s = re.sub(r"-+", "-", s).strip("-")
    return (s[:max_len] or "skill").strip("-")


def parse_skill_md(path: Path) -> Optional[SkillPackage]:
    if not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None

    name = path.parent.name
    description = ""
    triggers: List[str] = []
    meta: Dict[str, Any] = {"skill_md": str(path)}

    body = text
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            front = parts[1]
            body = parts[2].strip()
            for line in front.splitlines():
                line = line.strip()
                if line.startswith("name:"):
                    name = line.split(":", 1)[1].strip().strip('"\'')
                elif line.startswith("description:"):
                    description = line.split(":", 1)[1].strip().strip('"\'')
                elif line.startswith("triggers:"):
                    raw = line.split(":", 1)[1].strip()
                    triggers = [t.strip() for t in raw.split(",") if t.strip()]

    if not description and body:
        description = body.splitlines()[0][:200]

    source = "generated" if "_generated" in str(path) else "manual"
    return SkillPackage(
        name=name,
        description=description,
        path=str(path.parent),
        source=source,
        triggers=triggers,
        meta={**meta, "body_preview": body[:300]},
    )


class SkillService:
    def __init__(self, skills_dir: Path):
        self.skills_dir = skills_dir
        self.generated_dir = skills_dir / "_generated"
        self.generated_dir.mkdir(parents=True, exist_ok=True)

    def list_packages(self) -> List[SkillPackage]:
        packages: Dict[str, SkillPackage] = {}

        for py in sorted(self.skills_dir.glob("*.py")):
            if py.name.startswith("_"):
                continue
            packages[py.stem] = SkillPackage(
                name=py.stem,
                description=f"Python 插件 {py.name}",
                path=str(py),
                source="handler",
            )

        for skill_md in sorted(self.skills_dir.rglob("SKILL.md")):
            pkg = parse_skill_md(skill_md)
            if pkg:
                packages[pkg.name] = pkg

        return list(packages.values())

    def save_generated_skill(
        self,
        *,
        title: str,
        body: str,
        description: str,
        source_kind: str,
        branch_id: Optional[str] = None,
        task_id: Optional[str] = None,
        confidence: float = 0.6,
    ) -> Optional[Path]:
        """写入 skills/_generated/<slug>/SKILL.md"""
        body = (body or "").strip()
        if len(body) < 40:
            return None

        slug = _slugify(title)
        ts = int(time.time())
        folder = self.generated_dir / f"{ts}_{slug}"
        if folder.exists():
            folder = self.generated_dir / f"{ts}_{slug}_{branch_id[:8] if branch_id else 'x'}"

        folder.mkdir(parents=True, exist_ok=True)
        skill_md = folder / "SKILL.md"
        content = f"""---
name: {slug}
description: {description[:500]}
source: {source_kind}
branch_id: {branch_id or ""}
task_id: {task_id or ""}
confidence: {confidence}
created_at: {ts}
---

# {title}

{body}
"""
        skill_md.write_text(content, encoding="utf-8")
        return skill_md

    def try_capture_from_chat(
        self,
        *,
        branch_id: str,
        task_id: str,
        task_label: str,
        user_message: str,
        assistant_message: str,
    ) -> Optional[Path]:
        if len(assistant_message.strip()) < 120:
            return None
        title = f"chat-{task_label[:30]}"
        desc = f"分支对话沉淀：针对「{user_message[:80]}」"
        body = (
            f"**上下文**: {task_label}\n\n"
            f"**用户**: {user_message[:500]}\n\n"
            f"**结论**:\n{assistant_message.strip()[:2000]}"
        )
        return self.save_generated_skill(
            title=title,
            body=body,
            description=desc,
            source_kind="branch_chat",
            branch_id=branch_id,
            task_id=task_id,
            confidence=0.55,
        )

    def try_capture_from_evaluation(
        self,
        *,
        branch_id: str,
        task_id: str,
        task_label: str,
        score: float,
        reasoning: str,
    ) -> Optional[Path]:
        if score < 7.0 or not (reasoning or "").strip():
            return None
        title = f"eval-{task_label[:30]}-score{int(score)}"
        desc = f"评估 {score:.1f}/10 沉淀的可复用模式"
        body = f"**分支**: {task_label}\n\n**评分**: {score}/10\n\n**理由**:\n{reasoning.strip()[:2000]}"
        return self.save_generated_skill(
            title=title,
            body=body,
            description=desc,
            source_kind="evaluate_branch",
            branch_id=branch_id,
            task_id=task_id,
            confidence=min(score / 10.0, 1.0),
        )

    def try_capture_from_merge(
        self,
        *,
        task_id: str,
        target_branch_id: str,
        merge_summary: str,
        strategy: str,
        score: Optional[float] = None,
    ) -> Optional[Path]:
        text = (merge_summary or "").strip()
        if len(text) < 80:
            return None
        title = f"merge-{strategy}-{task_id[:8]}"
        desc = f"合并策略 {strategy} 的总结（目标分支 {target_branch_id[:12]}）"
        body = text[:3000]
        if score is not None:
            body = f"**合并评分**: {score}\n\n{body}"
        return self.save_generated_skill(
            title=title,
            body=body,
            description=desc,
            source_kind="merge",
            branch_id=target_branch_id,
            task_id=task_id,
            confidence=0.7,
        )
