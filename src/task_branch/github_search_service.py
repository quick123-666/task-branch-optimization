"""GitHub 仓库搜索"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

try:
    import httpx
except ImportError:
    httpx = None

GITHUB_API = "https://api.github.com/search/repositories"
USER_AGENT = "TaskBranch-Optimization/2.0"


async def search_github_repos(
    query: str,
    *,
    language: Optional[str] = None,
    sort: str = "stars",
    limit: int = 10,
) -> Dict[str, Any]:
    query = (query or "").strip()
    if not query:
        return {"ok": False, "error": "搜索词不能为空"}

    if httpx is None:
        return {"ok": False, "error": "未安装 httpx"}

    limit = max(1, min(int(limit or 10), 30))
    sort = sort if sort in ("stars", "forks", "updated") else "stars"

    q = query
    if language:
        q = f"{query} language:{language.strip()}"

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(
                GITHUB_API,
                params={
                    "q": q,
                    "sort": sort,
                    "order": "desc",
                    "per_page": limit,
                },
                headers=headers,
            )
            if resp.status_code == 403:
                return {
                    "ok": False,
                    "error": "GitHub API 速率限制，请在 .env 设置 GITHUB_TOKEN 后重试",
                }
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        return {"ok": False, "query": query, "error": f"GitHub 搜索失败: {exc}"}

    items: List[Dict[str, Any]] = []
    for repo in data.get("items") or []:
        items.append(
            {
                "name": repo.get("full_name"),
                "url": repo.get("html_url"),
                "description": repo.get("description") or "",
                "stars": repo.get("stargazers_count", 0),
                "forks": repo.get("forks_count", 0),
                "language": repo.get("language"),
                "updated_at": repo.get("updated_at"),
                "topics": repo.get("topics") or [],
            }
        )

    lines = []
    for i, repo in enumerate(items, 1):
        desc = (repo["description"] or "无描述")[:120]
        lang = repo["language"] or "—"
        lines.append(
            f"{i}. {repo['name']} (stars:{repo['stars']}, forks:{repo['forks']}, lang:{lang})\n"
            f"   {repo['url']}\n"
            f"   {desc}"
        )

    return {
        "ok": True,
        "query": query,
        "github_q": q,
        "total_count": data.get("total_count", 0),
        "count": len(items),
        "results": items,
        "summary": "\n".join(lines) if lines else "未找到匹配的 GitHub 项目",
        "source": "GitHub API",
    }
