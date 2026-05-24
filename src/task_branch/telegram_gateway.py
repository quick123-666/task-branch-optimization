"""Telegram 轻网关：长轮询接入分支对话"""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set

import httpx


def telegram_enabled() -> bool:
    return bool(os.getenv("TELEGRAM_BOT_TOKEN", "").strip())


def _allowed_chat_ids() -> Optional[Set[str]]:
    raw = os.getenv("TELEGRAM_ALLOWED_CHAT_IDS", "").strip()
    if not raw:
        return None
    return {x.strip() for x in raw.split(",") if x.strip()}


@dataclass
class TelegramBinding:
    chat_id: str
    branch_id: str
    task_id: Optional[str] = None
    updated_at: float = 0.0


class TelegramBindingStorage:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._init_db()

    def _init_db(self) -> None:
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS telegram_bindings (
                chat_id TEXT PRIMARY KEY,
                branch_id TEXT NOT NULL,
                task_id TEXT,
                updated_at REAL
            )
            """
        )
        conn.commit()
        conn.close()

    def get(self, chat_id: str) -> Optional[TelegramBinding]:
        conn = sqlite3.connect(self.db_path)
        row = conn.execute(
            "SELECT chat_id, branch_id, task_id, updated_at FROM telegram_bindings WHERE chat_id = ?",
            (str(chat_id),),
        ).fetchone()
        conn.close()
        if not row:
            return None
        return TelegramBinding(chat_id=row[0], branch_id=row[1], task_id=row[2], updated_at=row[3] or 0)

    def set_binding(self, chat_id: str, branch_id: str, task_id: Optional[str] = None) -> None:
        now = time.time()
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            """
            INSERT INTO telegram_bindings (chat_id, branch_id, task_id, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET branch_id=excluded.branch_id, task_id=excluded.task_id, updated_at=excluded.updated_at
            """,
            (str(chat_id), branch_id, task_id, now),
        )
        conn.commit()
        conn.close()


BranchChatFn = Callable[..., Awaitable[Dict[str, Any]]]


class TelegramGateway:
    """Telegram Bot 长轮询网关"""

    API = "https://api.telegram.org/bot{token}/{method}"

    def __init__(
        self,
        token: str,
        binding_storage: TelegramBindingStorage,
        *,
        default_branch_id: Optional[str] = None,
        run_branch_chat: Optional[BranchChatFn] = None,
        on_reply: Optional[Callable[[str, str, str], Awaitable[None]]] = None,
    ):
        self.token = token
        self.bindings = binding_storage
        self.default_branch_id = default_branch_id
        self.run_branch_chat = run_branch_chat
        self.on_reply = on_reply
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._offset = 0
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=10.0))

    @property
    def is_running(self) -> bool:
        return self._running

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._poll_loop())
        me = await self._api("getMe")
        username = (me.get("result") or {}).get("username", "?")
        print(f"[Telegram] Bot 已启动 @{username}")

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        await self._client.aclose()

    async def _api(self, method: str, **params: Any) -> Dict[str, Any]:
        url = self.API.format(token=self.token, method=method)
        resp = await self._client.post(url, json=params)
        resp.raise_for_status()
        data = resp.json()
        if not data.get("ok"):
            raise RuntimeError(data.get("description", "Telegram API error"))
        return data

    async def send_message(self, chat_id: str, text: str) -> None:
        # Telegram 单条上限 4096
        chunk_size = 4000
        for i in range(0, len(text), chunk_size):
            await self._api(
                "sendMessage",
                chat_id=int(chat_id),
                text=text[i : i + chunk_size],
            )

    async def _poll_loop(self) -> None:
        while self._running:
            try:
                data = await self._api(
                    "getUpdates",
                    offset=self._offset,
                    timeout=30,
                    allowed_updates=["message"],
                )
                for upd in data.get("result") or []:
                    self._offset = max(self._offset, int(upd.get("update_id", 0)) + 1)
                    await self._handle_update(upd)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                print(f"[Telegram] 轮询异常: {exc}")
                await asyncio.sleep(3)

    async def _handle_update(self, update: Dict[str, Any]) -> None:
        msg = update.get("message") or {}
        chat = msg.get("chat") or {}
        chat_id = str(chat.get("id", ""))
        text = (msg.get("text") or "").strip()
        if not chat_id or not text:
            return

        allowed = _allowed_chat_ids()
        if allowed is not None and chat_id not in allowed:
            await self.send_message(chat_id, "未授权的对话 ID。")
            return

        if text.startswith("/bind "):
            branch_id = text.split(maxsplit=1)[1].strip()
            self.bindings.set_binding(chat_id, branch_id)
            await self.send_message(chat_id, f"已绑定分支 {branch_id[:16]}…")
            return

        if text == "/start":
            hint = (
                "Task Branch Telegram 网关\n\n"
                "发送 /bind <branch_id> 绑定分支\n"
                "之后直接发消息即可与分支对话"
            )
            if self.default_branch_id:
                hint += f"\n\n默认分支: {self.default_branch_id[:16]}…"
            await self.send_message(chat_id, hint)
            return

        binding = self.bindings.get(chat_id)
        branch_id = (binding.branch_id if binding else None) or self.default_branch_id
        if not branch_id:
            await self.send_message(chat_id, "请先 /bind <branch_id> 绑定分支。")
            return

        if not self.run_branch_chat:
            await self.send_message(chat_id, "对话服务未就绪。")
            return

        await self.send_message(chat_id, "思考中…")
        try:
            result = await self.run_branch_chat(chat_id=chat_id, branch_id=branch_id, message=text)
            reply = result.get("assistant_content") or result.get("content") or str(result)
            await self.send_message(chat_id, reply[:12000])
            if self.on_reply:
                await self.on_reply(chat_id, branch_id, reply)
        except Exception as exc:
            await self.send_message(chat_id, f"处理失败: {exc}")

    def status(self) -> Dict[str, Any]:
        return {
            "enabled": True,
            "running": self._running,
            "default_branch_id": self.default_branch_id,
            "allowed_chat_ids": list(_allowed_chat_ids() or []),
        }
