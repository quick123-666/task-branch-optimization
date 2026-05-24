"""Web 搜索（DuckDuckGo）"""

from __future__ import annotations

import asyncio
import re
from html import unescape
from typing import Any, Dict, List
from urllib.parse import parse_qs, unquote, urlparse

try:
    import httpx
except ImportError:
    httpx = None

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def _normalize_url(href: str) -> str:
    href = unescape(href or "").strip()
    if href.startswith("//"):
        return "https:" + href
    if "duckduckgo.com/l/?" in href or "duckduckgo.com/l/?uddg=" in href:
        parsed = urlparse(href)
        qs = parse_qs(parsed.query)
        uddg = qs.get("uddg", [""])[0]
        if uddg:
            return unquote(uddg)
    return href


async def _search_via_ddgs(query: str, max_results: int) -> List[Dict[str, str]]:
    try:
        from duckduckgo_search import DDGS
    except ImportError:
        return []

    def _run() -> List[Dict[str, str]]:
        items: List[Dict[str, str]] = []
        with DDGS() as ddgs:
            for row in ddgs.text(query, max_results=max_results):
                items.append(
                    {
                        "title": row.get("title") or "",
                        "url": row.get("href") or row.get("link") or "",
                        "snippet": row.get("body") or row.get("snippet") or "",
                    }
                )
        return items

    try:
        return await asyncio.to_thread(_run)
    except Exception:
        return []


async def _search_via_ddg_lite(query: str, max_results: int) -> List[Dict[str, str]]:
    if httpx is None:
        return []

    async with httpx.AsyncClient(follow_redirects=True, timeout=20.0) as client:
        resp = await client.post(
            "https://lite.duckduckgo.com/lite/",
            data={"q": query},
            headers={
                "User-Agent": USER_AGENT,
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        resp.raise_for_status()
        html = resp.text

    items: List[Dict[str, str]] = []
    # lite 版：结果链接 + 下一行 snippet
    link_pat = re.compile(
        r'<a[^>]+class="result-link"[^>]+href="([^"]+)"[^>]*>([^<]+)</a>',
        re.I,
    )
    snippet_pat = re.compile(
        r'<td[^>]+class="result-snippet"[^>]*>([^<]+)</td>',
        re.I,
    )
    links = link_pat.findall(html)
    snippets = snippet_pat.findall(html)

    for i, (href, title) in enumerate(links[:max_results]):
        snippet = unescape(snippets[i]).strip() if i < len(snippets) else ""
        items.append(
            {
                "title": unescape(title).strip(),
                "url": _normalize_url(href),
                "snippet": snippet,
            }
        )
    return items


async def _search_via_ddg_html(query: str, max_results: int) -> List[Dict[str, str]]:
    if httpx is None:
        return []

    async with httpx.AsyncClient(follow_redirects=True, timeout=20.0) as client:
        resp = await client.post(
            "https://html.duckduckgo.com/html/",
            data={"q": query},
            headers={
                "User-Agent": USER_AGENT,
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        resp.raise_for_status()
        html = resp.text

    items: List[Dict[str, str]] = []
    blocks = re.split(r'<div class="result results_links', html)
    for block in blocks[1 : max_results + 1]:
        link_m = re.search(r'class="result__a"[^>]+href="([^"]+)"[^>]*>([^<]+)', block)
        snip_m = re.search(r'class="result__snippet"[^>]*>([^<]+)', block)
        if not link_m:
            continue
        items.append(
            {
                "title": unescape(link_m.group(2)).strip(),
                "url": _normalize_url(link_m.group(1)),
                "snippet": unescape(snip_m.group(1)).strip() if snip_m else "",
            }
        )
    return items


def _format_summary(items: List[Dict[str, str]]) -> str:
    lines: List[str] = []
    for i, item in enumerate(items, 1):
        lines.append(f"{i}. {item['title']}")
        if item["url"]:
            lines.append(f"   {item['url']}")
        if item["snippet"]:
            lines.append(f"   {item['snippet'][:200]}")
    return "\n".join(lines)


async def search_web(query: str, max_results: int = 5) -> Dict[str, Any]:
    query = (query or "").strip()
    if not query:
        return {"ok": False, "error": "搜索词不能为空"}

    max_results = max(1, min(int(max_results or 5), 10))

    items: List[Dict[str, str]] = []
    source = "DuckDuckGo"

    for fetcher in (_search_via_ddgs, _search_via_ddg_lite, _search_via_ddg_html):
        try:
            items = await fetcher(query, max_results)
        except Exception:
            items = []
        if items:
            break

    if not items:
        return {
            "ok": False,
            "query": query,
            "error": "搜索无结果或网络受限，请稍后重试或换关键词",
        }

    return {
        "ok": True,
        "query": query,
        "source": source,
        "count": len(items),
        "results": items,
        "summary": _format_summary(items),
    }
