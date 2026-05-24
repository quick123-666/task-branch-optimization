"""MCP 客户端：stdio 连接外部 MCP Server 并注册为 Agent 工具"""

from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .tool_registry import ToolContext, ToolRegistry


def mcp_enabled() -> bool:
    return os.getenv("MCP_ENABLED", "false").lower() in ("1", "true", "yes")


def _load_server_configs(project_root: Path) -> Dict[str, Dict[str, Any]]:
    raw = os.getenv("MCP_SERVERS_JSON", "").strip()
    if raw:
        try:
            data = json.loads(raw)
            if isinstance(data, dict) and "servers" in data:
                return data["servers"]
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass

    cfg_path = project_root / "mcp_servers.json"
    if cfg_path.is_file():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            return data.get("servers", data) if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            pass
    return {}


def _safe_tool_name(server: str, tool: str) -> str:
    base = re.sub(r"[^\w]+", "_", f"mcp_{server}_{tool}").strip("_").lower()
    return base[:64] or "mcp_tool"


@dataclass
class MCPServerSession:
    name: str
    command: List[str]
    process: subprocess.Popen
    lock: threading.Lock = field(default_factory=threading.Lock)
    request_id: int = 0
    tools: List[Dict[str, Any]] = field(default_factory=list)

    def _next_id(self) -> int:
        self.request_id += 1
        return self.request_id

    def _send(self, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        header = f"Content-Length: {len(body)}\r\n\r\n".encode("ascii")
        self.process.stdin.write(header + body)
        self.process.stdin.flush()

    def _recv(self) -> Dict[str, Any]:
        headers: Dict[str, str] = {}
        while True:
            line = self.process.stdout.readline()
            if not line:
                raise RuntimeError("MCP server stdout closed")
            line = line.decode("utf-8", errors="replace").strip()
            if not line:
                break
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()
        length = int(headers.get("content-length", "0"))
        if length <= 0:
            raise RuntimeError("Invalid MCP Content-Length")
        body = self.process.stdout.read(length)
        return json.loads(body.decode("utf-8"))

    def request(self, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        with self.lock:
            req_id = self._next_id()
            self._send(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "method": method,
                    "params": params or {},
                }
            )
            while True:
                msg = self._recv()
                if msg.get("id") == req_id:
                    if "error" in msg:
                        raise RuntimeError(msg["error"])
                    return msg.get("result") or {}

    def initialize(self) -> None:
        self.request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "task-branch", "version": "2.0"},
            },
        )
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})

    def list_tools(self) -> List[Dict[str, Any]]:
        result = self.request("tools/list")
        tools = result.get("tools") or []
        self.tools = tools
        return tools

    def call_tool(self, name: str, arguments: Dict[str, Any]) -> str:
        result = self.request("tools/call", {"name": name, "arguments": arguments})
        content = result.get("content") or []
        parts: List[str] = []
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text":
                    parts.append(str(block.get("text", "")))
                else:
                    parts.append(json.dumps(block, ensure_ascii=False))
            else:
                parts.append(str(block))
        if result.get("isError"):
            return json.dumps({"ok": False, "error": "\n".join(parts) or "MCP tool error"}, ensure_ascii=False)
        return "\n".join(parts) if parts else json.dumps(result, ensure_ascii=False)

    def close(self) -> None:
        try:
            self.process.terminate()
        except Exception:
            pass


class MCPManager:
    """管理多个 MCP Server 会话并注册工具"""

    def __init__(self, project_root: Path):
        self.project_root = project_root
        self.sessions: Dict[str, MCPServerSession] = {}
        self.registered_tools: List[str] = []

    def connect_all(self) -> List[str]:
        if not mcp_enabled():
            return []
        configs = _load_server_configs(self.project_root)
        connected: List[str] = []
        for name, cfg in configs.items():
            if not cfg.get("enabled", True):
                continue
            try:
                session = self._connect_server(name, cfg)
                self.sessions[name] = session
                connected.append(name)
                print(f"[MCP] 已连接: {name} ({len(session.tools)} 工具)")
            except Exception as exc:
                print(f"[MCP] 连接失败 {name}: {exc}")
        return connected

    def _connect_server(self, name: str, cfg: Dict[str, Any]) -> MCPServerSession:
        command = cfg.get("command")
        if not command:
            raise ValueError("缺少 command")
        args = cfg.get("args") or []
        if isinstance(command, str):
            cmd = [command, *args]
        else:
            cmd = list(command) + list(args)

        env = os.environ.copy()
        extra_env = cfg.get("env") or {}
        env.update({str(k): str(v) for k, v in extra_env.items()})

        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(cfg.get("cwd") or self.project_root),
            env=env,
        )
        session = MCPServerSession(name=name, command=cmd, process=proc)
        session.initialize()
        session.list_tools()
        return session

    def register_tools(self, registry: ToolRegistry) -> List[str]:
        registered: List[str] = []
        for server_name, session in self.sessions.items():
            for tool in session.tools:
                tname = tool.get("name") or "unknown"
                reg_name = _safe_tool_name(server_name, tname)
                if registry.get(reg_name):
                    continue
                description = tool.get("description") or f"MCP {server_name}/{tname}"
                parameters = tool.get("inputSchema") or {
                    "type": "object",
                    "properties": {},
                }

                def _make_handler(s: MCPServerSession, original: str) -> Callable:
                    async def handler(args: Dict[str, Any], _ctx: ToolContext) -> str:
                        loop = asyncio.get_event_loop()
                        return await loop.run_in_executor(
                            None, lambda: s.call_tool(original, args)
                        )

                    return handler

                registry.register(
                    reg_name,
                    f"[MCP:{server_name}] {description}",
                    parameters,
                    _make_handler(session, tname),
                    source=f"mcp:{server_name}",
                )
                registered.append(reg_name)
        self.registered_tools = registered
        return registered

    def shutdown(self) -> None:
        for session in self.sessions.values():
            session.close()
        self.sessions.clear()

    def status(self) -> Dict[str, Any]:
        return {
            "enabled": mcp_enabled(),
            "servers": [
                {
                    "name": name,
                    "tools": [t.get("name") for t in s.tools],
                    "command": s.command,
                }
                for name, s in self.sessions.items()
            ],
            "registered_tools": self.registered_tools,
        }


def load_mcp_tools(registry: ToolRegistry, project_root: Path) -> MCPManager:
    manager = MCPManager(project_root)
    manager.connect_all()
    manager.register_tools(registry)
    return manager
