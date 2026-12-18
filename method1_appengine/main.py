"""方案 1（服务端）：部署到谷歌应用引擎（App Engine）的极简回显服务。

部署后，谷歌网关会自动根据内部 IP 地理数据库向请求注入以下只读请求头：
- X-Appengine-Country
- X-Appengine-Region
- X-Appengine-City
- X-Appengine-CityLatLong

本地也可以直接运行本文件启动模拟服务进行联调：
    python method1_appengine/main.py
"""

import json
import os
from wsgiref.simple_server import make_server


def app(environ, start_response):
    forwarded_for = environ.get("HTTP_X_FORWARDED_FOR", "")
    client_ip = forwarded_for.split(",")[0].strip() if forwarded_for else environ.get("REMOTE_ADDR", "")

    country = environ.get("HTTP_X_APPENGINE_COUNTRY", "")
    region = environ.get("HTTP_X_APPENGINE_REGION", "")
    city = environ.get("HTTP_X_APPENGINE_CITY", "")
    lat_long = environ.get("HTTP_X_APPENGINE_CITYLATLONG", "")

    is_appengine = bool(country or region or city or lat_long)

    payload = {
        "source": "google_appengine_headers" if is_appengine else "local_simulation",
        "ip": client_ip,
        "country": country or None,
        "region": region or None,
        "city": city or None,
        "lat_long": lat_long or None,
        "maps_url": f"https://www.google.com/maps?q={lat_long}" if lat_long else None,
        "note": (
            "来自谷歌应用引擎网关注入的内部地理位置请求头"
            if is_appengine
            else "当前为本地模拟运行，未经过谷歌应用引擎网关，因此地理请求头为空"
        ),
    }

    body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    headers = [
        ("Content-Type", "application/json; charset=utf-8"),
        ("Cache-Control", "no-store"),
        ("Content-Length", str(len(body))),
    ]
    start_response("200 OK", headers)
    return [body]


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print(f"本地模拟服务已启动: http://127.0.0.1:{port}")
    print("按 Ctrl+C 停止服务。")
    with make_server("127.0.0.1", port, app) as httpd:
        httpd.serve_forever()
