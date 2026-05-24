"""从项目 skills/ 目录加载 Python 插件与 SKILL 包"""

from __future__ import annotations

import importlib.util
import inspect
from pathlib import Path
from typing import Any, Callable, Optional

from .tool_registry import ToolRegistry


def _load_register_from_file(registry: ToolRegistry, path: Path, mod_label: str, ctx: dict) -> bool:
    spec = importlib.util.spec_from_file_location(mod_label, path)
    if not spec or not spec.loader:
        return False
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        print(f"[skills] 跳过 {path.name}: {exc}")
        return False

    register_fn: Optional[Callable[..., Any]] = getattr(module, "register", None)
    if not callable(register_fn):
        return False

    try:
        sig = inspect.signature(register_fn)
        if len(sig.parameters) >= 2:
            register_fn(registry, **ctx)
        else:
            register_fn(registry)
        return True
    except Exception as exc:
        print(f"[skills] 注册失败 {path.name}: {exc}")
        return False


def load_skill_plugins(
    registry: ToolRegistry,
    skills_dir: Path,
    *,
    init_context: Optional[dict] = None,
) -> list[str]:
    """
    扫描 skills：
    - skills/*.py → register(registry)
    - skills/*/handler.py → register(registry)
    - skills/_generated/*/handler.py → register(registry)

    返回已加载的模块/包名列表。
    """
    loaded: list[str] = []
    if not skills_dir.is_dir():
        return loaded

    ctx = init_context or {}

    for path in sorted(skills_dir.glob("*.py")):
        if path.name.startswith("_"):
            continue
        if _load_register_from_file(registry, path, f"tb_skill_{path.stem}", ctx):
            loaded.append(path.stem)
            print(f"[skills] 已加载: {path.name}")

    for handler in sorted(skills_dir.glob("*/handler.py")):
        if handler.parent.name.startswith("_"):
            continue
        label = handler.parent.name
        if _load_register_from_file(registry, handler, f"tb_skill_pkg_{label}", ctx):
            loaded.append(label)
            print(f"[skills] 已加载包: {label}/handler.py")

    gen_dir = skills_dir / "_generated"
    if gen_dir.is_dir():
        for handler in sorted(gen_dir.glob("*/handler.py")):
            label = f"_generated/{handler.parent.name}"
            if _load_register_from_file(registry, handler, f"tb_skill_{label.replace('/', '_')}", ctx):
                loaded.append(label)
                print(f"[skills] 已加载: {label}")

    return loaded
