"""CLI 天气查询"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from task_branch.weather_service import WeatherService, get_default_city


async def main():
    import argparse

    parser = argparse.ArgumentParser(description="查询城市天气（Open-Meteo）")
    parser.add_argument("city", nargs="?", default=get_default_city(), help="城市名")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args()

    svc = WeatherService()
    data = await svc.get_weather(args.city)

    if args.json:
        import json

        print(json.dumps(data, ensure_ascii=False, indent=2))
        return

    if data.get("ok"):
        print(data["summary"])
    else:
        print(f"错误: {data.get('error')}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
