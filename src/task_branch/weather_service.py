"""天气查询（Open-Meteo，无需 API Key）"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, Optional

try:
    import httpx
except ImportError:
    httpx = None

# WMO 天气代码 → 中文简述
WMO_LABELS: Dict[int, str] = {
    0: "晴",
    1: "大部晴朗",
    2: "局部多云",
    3: "阴",
    45: "雾",
    48: "雾凇",
    51: "小毛毛雨",
    53: "毛毛雨",
    55: "大毛毛雨",
    61: "小雨",
    63: "中雨",
    65: "大雨",
    71: "小雪",
    73: "中雪",
    75: "大雪",
    80: "小阵雨",
    81: "阵雨",
    82: "大阵雨",
    95: "雷暴",
    96: "雷暴伴小冰雹",
    99: "雷暴伴大冰雹",
}


def get_default_city() -> str:
    return os.getenv("WEATHER_DEFAULT_CITY", "北京").strip() or "北京"


def extract_city_from_message(text: str) -> Optional[str]:
    """从用户消息中尽量提取城市名"""
    text = (text or "").strip()
    if not text:
        return None

    patterns = [
        r"(?:查|看|搜)?(?:一下|下)?\s*(.+?)的?天气",
        r"天气(?:怎么样|如何|怎样)?\s*(?:在|于)?\s*(.+?)[\?？。!！]?$",
        r"(.+?)天气",
        r"weather\s+(?:in\s+)?(.+?)[\?？.!]?$",
        r"(.+?)\s+weather",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.I)
        if m:
            city = m.group(1).strip()
            city = re.sub(r"^(请|帮我|帮忙|查询|查一下)", "", city).strip()
            if city and len(city) <= 30:
                return city

    if re.search(r"天气|weather|气温|下雨|下雪", text, re.I):
        return get_default_city()
    return None


def is_weather_query(text: str) -> bool:
    return extract_city_from_message(text) is not None


class WeatherService:
    GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
    FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

    async def geocode(self, city: str) -> Optional[Dict[str, Any]]:
        if httpx is None:
            raise RuntimeError("请安装 httpx: pip install httpx")

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                self.GEO_URL,
                params={"name": city, "count": 1, "language": "zh", "format": "json"},
            )
            resp.raise_for_status()
            results = resp.json().get("results") or []
            return results[0] if results else None

    async def get_weather(self, city: str) -> Dict[str, Any]:
        city = (city or "").strip() or get_default_city()
        if httpx is None:
            return {"ok": False, "city_query": city, "error": "未安装 httpx，请运行 pip install httpx"}

        loc = await self.geocode(city)
        if not loc:
            return {
                "ok": False,
                "city_query": city,
                "error": f"未找到城市「{city}」，请换更具体的地名（如「杭州」）",
            }

        lat, lon = loc["latitude"], loc["longitude"]
        name = loc.get("name", city)
        admin = loc.get("admin1") or loc.get("country") or ""

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                self.FORECAST_URL,
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
                    "daily": "weather_code,temperature_2m_max,temperature_2m_min",
                    "timezone": "auto",
                    "forecast_days": 1,
                },
            )
            resp.raise_for_status()
            data = resp.json()

        current = data.get("current") or {}
        daily = data.get("daily") or {}
        code = int(current.get("weather_code", -1))
        label = WMO_LABELS.get(code, f"代码{code}")

        daily_high = daily.get("temperature_2m_max", [None])[0]
        daily_low = daily.get("temperature_2m_min", [None])[0]

        result = {
            "ok": True,
            "city_query": city,
            "location": {
                "name": name,
                "admin": admin,
                "latitude": lat,
                "longitude": lon,
            },
            "current": {
                "temperature_c": current.get("temperature_2m"),
                "humidity_pct": current.get("relative_humidity_2m"),
                "wind_speed_kmh": current.get("wind_speed_10m"),
                "weather_code": code,
                "description": label,
            },
            "today": {
                "high_c": daily_high,
                "low_c": daily_low,
            },
            "source": "Open-Meteo",
        }
        result["summary"] = self.format_summary(result)
        return result

    def format_summary(self, data: Dict[str, Any]) -> str:
        if not data.get("ok"):
            return data.get("error", "查询失败")

        loc = data["location"]
        cur = data["current"]
        today = data["today"]
        place = loc["name"]
        if loc.get("admin") and loc["admin"] != place:
            place = f"{place}（{loc['admin']}）"

        parts = [
            f"{place}",
            f"现在 {cur['description']}，{cur['temperature_c']}°C",
            f"湿度 {cur['humidity_pct']}%",
            f"风速 {cur['wind_speed_kmh']} km/h",
        ]
        if today.get("high_c") is not None and today.get("low_c") is not None:
            parts.append(f"今日 {today['low_c']}~{today['high_c']}°C")
        return " · ".join(parts)

    async def context_for_chat(self, user_message: str) -> Optional[str]:
        city = extract_city_from_message(user_message)
        if not city:
            return None
        data = await self.get_weather(city)
        if not data.get("ok"):
            return f"【天气查询】{data.get('error', '失败')}"
        return f"【实时天气 · {data['summary']}】\n（数据来源 Open-Meteo，供回答参考）"


weather_service = WeatherService()
