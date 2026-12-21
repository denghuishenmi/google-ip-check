"""方案 2 兼容入口：复用 google_ip_check.probes.check_via_maps_geolocation。"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from google_ip_check.probes.client import create_async_client  # noqa: E402
from google_ip_check.probes.extras import check_via_maps_geolocation  # noqa: E402


async def _run(api_key: str, proxy: str | None, timeout: int) -> dict:
    async with create_async_client(proxy=proxy, timeout=float(timeout)) as client:
        return await check_via_maps_geolocation(client, api_key, timeout=float(timeout))


def print_result(result: dict) -> None:
    print("=" * 60)
    print("【方案 2】谷歌地图地理定位接口检测结果")
    print("=" * 60)
    if not result.get("ok"):
        print(f"检测失败: {result.get('error')}")
        return
    print(f"纬度 (lat)     : {result.get('lat')}")
    print(f"经度 (lng)     : {result.get('lng')}")
    print(f"估算半径 (米)  : {result.get('accuracy_meters')}")
    if result.get("maps_url"):
        print(f"地图查看链接   : {result.get('maps_url')}")


def main() -> int:
    parser = argparse.ArgumentParser(description="调用谷歌地图地理定位接口验证当前出口在谷歌库中的位置")
    parser.add_argument("--key", default=os.environ.get("GOOGLE_MAPS_API_KEY", "").strip())
    parser.add_argument("--proxy", default=os.environ.get("CHECK_PROXY", "").strip() or None)
    parser.add_argument("--timeout", type=int, default=15)
    args = parser.parse_args()

    if not args.key:
        print("未提供谷歌地图接口密钥。请通过 --key 或环境变量 GOOGLE_MAPS_API_KEY 传入。")
        return 1

    result = asyncio.run(_run(args.key, args.proxy, args.timeout))
    print_result(result)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
