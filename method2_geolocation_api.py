"""方案 2：调用谷歌地图地理定位官方接口（仅依靠当前请求出口地址解析经纬度）。

接口：POST https://www.googleapis.com/geolocation/v1/geolocate?key=你的密钥
请求体：{"considerIp": true}

用法示例：
    python method2_geolocation_api.py --key 你的密钥
    python method2_geolocation_api.py --key 你的密钥 --proxy http://127.0.0.1:7890
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request


ENDPOINT = "https://www.googleapis.com/geolocation/v1/geolocate"


def build_opener(proxy: str | None = None):
    handlers = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return urllib.request.build_opener(*handlers)


def check_via_maps_geolocation(api_key: str, proxy: str | None = None, timeout: int = 15) -> dict:
    opener = build_opener(proxy)
    url = f"{ENDPOINT}?{urllib.parse.urlencode({'key': api_key})}"
    body = json.dumps({"considerIp": True}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with opener.open(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            loc = data.get("location", {})
            lat = loc.get("lat")
            lng = loc.get("lng")
            accuracy = data.get("accuracy")
            return {
                "ok": True,
                "lat": lat,
                "lng": lng,
                "accuracy_meters": accuracy,
                "maps_url": f"https://www.google.com/maps?q={lat},{lng}" if lat is not None and lng is not None else None,
                "raw": data,
            }
    except urllib.error.HTTPError as exc:
        raw_err = exc.read().decode("utf-8", errors="replace")
        try:
            err_json = json.loads(raw_err)
            msg = err_json.get("error", {}).get("message", raw_err)
        except Exception:
            msg = raw_err
        return {"ok": False, "error": f"HTTP {exc.code}: {msg}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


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
    parser.add_argument(
        "--key",
        default=os.environ.get("GOOGLE_MAPS_API_KEY", "").strip(),
        help="谷歌地图接口密钥，或设置环境变量 GOOGLE_MAPS_API_KEY",
    )
    parser.add_argument(
        "--proxy",
        default=os.environ.get("CHECK_PROXY", "").strip() or None,
        help="可选代理地址，例如 http://127.0.0.1:7890（不填则自动沿用系统代理）",
    )
    parser.add_argument("--timeout", type=int, default=15, help="请求超时秒数，默认 15")
    args = parser.parse_args()

    if not args.key:
        print("未提供谷歌地图接口密钥。请通过 --key 或环境变量 GOOGLE_MAPS_API_KEY 传入。")
        print("前置条件：在谷歌云控制台启用 Geolocation API 并创建密钥。")
        return 1

    result = check_via_maps_geolocation(args.key, proxy=args.proxy, timeout=args.timeout)
    print_result(result)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
