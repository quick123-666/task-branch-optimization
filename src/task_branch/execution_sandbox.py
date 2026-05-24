"""分支内安全执行：shell / 读写文件（路径白名单）"""

from __future__ import annotations

import asyncio
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_TIMEOUT = 60
MAX_OUTPUT_CHARS = 32_000

# 明显危险命令片段（简单 denylist）
_DENY_PATTERNS = [
    re.compile(p, re.I)
    for p in (
        r"rm\s+-rf",
        r"del\s+/[fs]",
        r"format\s+",
        r"mkfs\.",
        r":\(\)\{",
        r"shutdown",
        r"reboot",
        r"reg\s+delete",
    )
]


def exec_tools_enabled() -> bool:
    return os.getenv("EXEC_TOOLS_ENABLED", "true").lower() in ("1", "true", "yes")


def exec_write_enabled() -> bool:
    return os.getenv("EXEC_ALLOW_WRITE", "true").lower() in ("1", "true", "yes")


def get_workspace_roots(project_root: Path) -> List[Path]:
    roots = [project_root.resolve()]
    extra = os.getenv("EXEC_EXTRA_DIRS", "").strip()
    if extra:
        for part in extra.split(os.pathsep if os.pathsep in extra else ","):
            p = Path(part.strip()).expanduser()
            if p.is_dir():
                roots.append(p.resolve())
    return roots


def resolve_safe_path(
    raw_path: str,
    *,
    project_root: Path,
    cwd: Optional[str] = None,
) -> Tuple[Optional[Path], Optional[str]]:
    """解析路径并确保落在 workspace 白名单内"""
    if not raw_path or not str(raw_path).strip():
        return None, "path 不能为空"

    roots = get_workspace_roots(project_root)
    base = Path(cwd).expanduser() if cwd else project_root
    if not base.is_absolute():
        base = (project_root / base).resolve()
    else:
        base = base.resolve()

    target = Path(raw_path).expanduser()
    if not target.is_absolute():
        target = (base / target).resolve()
    else:
        target = target.resolve()

    for root in roots:
        try:
            target.relative_to(root)
            return target, None
        except ValueError:
            continue
    return None, f"路径不在允许范围内: {target}"


def _check_command(command: str) -> Optional[str]:
    cmd = (command or "").strip()
    if not cmd:
        return "command 不能为空"
    if len(cmd) > 4000:
        return "command 过长"
    for pat in _DENY_PATTERNS:
        if pat.search(cmd):
            return "命令被安全策略拒绝"
    return None


async def run_shell(
    command: str,
    *,
    project_root: Path,
    cwd: Optional[str] = None,
    timeout: Optional[int] = None,
) -> Dict[str, Any]:
    err = _check_command(command)
    if err:
        return {"ok": False, "error": err}

    work_dir = project_root
    if cwd:
        resolved, path_err = resolve_safe_path(cwd, project_root=project_root)
        if path_err:
            return {"ok": False, "error": path_err}
        work_dir = resolved  # type: ignore[assignment]

    timeout = min(max(int(timeout or os.getenv("EXEC_TIMEOUT", DEFAULT_TIMEOUT)), 5), 300)

    try:
        proc = await asyncio.create_subprocess_shell(
            command,
            cwd=str(work_dir),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return {"ok": False, "error": f"命令超时（>{timeout}s）", "cwd": str(work_dir)}

        stdout = (stdout_b or b"").decode("utf-8", errors="replace")
        stderr = (stderr_b or b"").decode("utf-8", errors="replace")
        combined = stdout + (f"\n[stderr]\n{stderr}" if stderr.strip() else "")
        truncated = len(combined) > MAX_OUTPUT_CHARS
        if truncated:
            combined = combined[:MAX_OUTPUT_CHARS] + "\n…(输出已截断)"

        return {
            "ok": proc.returncode == 0,
            "exit_code": proc.returncode,
            "cwd": str(work_dir),
            "command": command,
            "output": combined,
            "truncated": truncated,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc), "cwd": str(work_dir)}


def read_file_content(
    path: str,
    *,
    project_root: Path,
    cwd: Optional[str] = None,
    max_bytes: int = 256_000,
) -> Dict[str, Any]:
    resolved, err = resolve_safe_path(path, project_root=project_root, cwd=cwd)
    if err:
        return {"ok": False, "error": err}
    assert resolved is not None

    if not resolved.is_file():
        return {"ok": False, "error": f"不是文件: {resolved}"}

    size = resolved.stat().st_size
    if size > max_bytes:
        return {"ok": False, "error": f"文件过大 ({size} bytes)，上限 {max_bytes}"}

    try:
        text = resolved.read_text(encoding="utf-8", errors="replace")
        return {"ok": True, "path": str(resolved), "size": size, "content": text}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def write_file_content(
    path: str,
    content: str,
    *,
    project_root: Path,
    cwd: Optional[str] = None,
    append: bool = False,
) -> Dict[str, Any]:
    if not exec_write_enabled():
        return {"ok": False, "error": "写文件已禁用（EXEC_ALLOW_WRITE=false）"}

    resolved, err = resolve_safe_path(path, project_root=project_root, cwd=cwd)
    if err:
        return {"ok": False, "error": err}
    assert resolved is not None

    try:
        resolved.parent.mkdir(parents=True, exist_ok=True)
        mode = "a" if append else "w"
        with open(resolved, mode, encoding="utf-8") as f:
            f.write(content or "")
        return {
            "ok": True,
            "path": str(resolved),
            "bytes_written": len((content or "").encode("utf-8")),
            "append": append,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def list_directory(
    path: str,
    *,
    project_root: Path,
    cwd: Optional[str] = None,
    limit: int = 100,
) -> Dict[str, Any]:
    raw = (path or ".").strip()
    resolved, err = resolve_safe_path(raw, project_root=project_root, cwd=cwd)
    if err:
        return {"ok": False, "error": err}
    assert resolved is not None

    if not resolved.is_dir():
        return {"ok": False, "error": f"不是目录: {resolved}"}

    limit = min(max(int(limit or 100), 1), 500)
    entries: List[Dict[str, str]] = []
    try:
        for i, child in enumerate(sorted(resolved.iterdir(), key=lambda p: p.name.lower())):
            if i >= limit:
                break
            entries.append(
                {
                    "name": child.name,
                    "type": "dir" if child.is_dir() else "file",
                }
            )
        return {"ok": True, "path": str(resolved), "entries": entries, "count": len(entries)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
