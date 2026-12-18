"""方案 1（客户端）：请求自建谷歌应用引擎接口，查看谷歌内部地理库对当前出口的判定。

用法示例：
    python method1_appengine/client.py --url https://你的项目.appspot.com
    python method1_appengine/client.py --url http://127.0.0.1:8080
    python method1_appengine/client.py --url https://你的项目.appspot.com --proxy http://127.0.0.1:7890
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request


def build_opener(proxy: str | None = None):
    handlers = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return urllib.request.build_opener(*handlers)


def check_via_appengine(url: str, proxy: str | None = None, timeout: int = 15) -> dict:
    opener = build_opener(proxy)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
            return {"ok": True, "status": resp.status, "data": data}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        return {"ok": False, "error": f"HTTP {exc.code}: {detail[:300]}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def print_result(result: dict) -> None:
    print("=" * 60)
    print("【方案 1】谷歌应用引擎自建回显接口检测结果")
    print("=" * 60)
    if not result.get("ok"):
        print(f"检测失败: {result.get('error')}")
        return

    data = result["data"]
    print(f"数据来源  : {data.get('source')}")
    print(f"识别出口  : {data.get('ip')}")
    print(f"国家/地区 : {data.get('country')}")
    print(f"省/州代码 : {data.get('region')}")
    print(f"城市名称  : {data.get('city')}")
    print(f"经纬度    : {data.get('lat_long')}")
    if data.get("maps_url"):
        print(f"地图定位  : {data.get('maps_url')}")
    if data.get("note"):
        print(f"说明      : {data.get('note')}")


def main() -> int:
    parser = argparse.ArgumentParser(description="调用自建谷歌应用引擎接口验证当前出口归属地")
    parser.add_argument(
        "--url",
        default=os.environ.get("APPENGINE_CHECK_URL", "").strip(),
        help="已部署的谷歌应用引擎地址，或设置环境变量 APPENGINE_CHECK_URL",
    )
    parser.add_argument(
        "--proxy",
        default=os.environ.get("CHECK_PROXY", "").strip() or None,
        help="可选代理地址，例如 http://127.0.0.1:7890（不填则自动沿用系统代理）",
    )
    parser.add_argument("--timeout", type=int, default=15, help="请求超时秒数，默认 15")
    args = parser.parse_args()

    if not args.url:
        print("未提供应用引擎地址。请先部署 method1_appengine 目录，然后通过 --url 或环境变量 APPENGINE_CHECK_URL 传入网址。")
        print("本地联调可先运行: python method1_appengine/main.py")
        print("再运行:           python method1_appengine/client.py --url http://127.0.0.1:8080")
        return 1

    result = check_via_appengine(args.url, proxy=args.proxy, timeout=args.timeout)
    print_result(result)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
