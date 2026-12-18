"""方案 3：免密钥零配置并发探测谷歌全系与跨大厂出口归属地及属性体检。

综合吸收以下开源项目精华，零第三方依赖（仅标准库），通过无痕并发会话探测：
- 来自 vernette/ipregion：谷歌登录入口 region、影音 sw.js_data、轻量会员接口、视频边缘机房、搜索人机验证
- 来自 lmc999/RegionRestrictionCheck：谷歌商店地区、谷歌大模型三位国家码、苹果全球探针、OneTrust 省州库
- 来自 xia-66/ip_check：www.google.cn 送中强特征、本地历史快照变更比对
- 来自 xykt/IPQuality：出口风险属性标签（机房/代理/移动网络）与 Cloudflare 边缘定位对照

用法示例：
    python method3_no_key_probe.py
    python method3_no_key_probe.py --proxy http://127.0.0.1:7890
    python method3_no_key_probe.py --json
    python method3_no_key_probe.py --no-state
"""

import argparse
import concurrent.futures
import html
import http.cookiejar
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import urllib.error
import urllib.request


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".last_state.json")

# 常见边缘机房三字机场码中文对照（谷歌视频 / Cloudflare 通用）
IATA_MAP = {
    "hkg": "中国香港",
    "tpe": "中国台湾·台北",
    "khh": "中国台湾·高雄",
    "nrt": "日本·东京(成田)",
    "hnd": "日本·东京(羽田)",
    "tyo": "日本·东京",
    "kix": "日本·大阪",
    "sin": "新加坡",
    "icn": "韩国·首尔",
    "sel": "韩国·首尔",
    "kul": "马来西亚·吉隆坡",
    "bkk": "泰国·曼谷",
    "mnl": "菲律宾·马尼拉",
    "syd": "澳大利亚·悉尼",
    "mel": "澳大利亚·墨尔本",
    "lax": "美国·洛杉矶",
    "sjc": "美国·圣何塞",
    "sfo": "美国·旧金山",
    "sea": "美国·西雅图",
    "iad": "美国·华盛顿",
    "ewr": "美国·纽约/纽瓦克",
    "lga": "美国·纽约",
    "ord": "美国·芝加哥",
    "dfw": "美国·达拉斯",
    "mia": "美国·迈阿密",
    "atl": "美国·亚特兰大",
    "den": "美国·丹佛",
    "yvr": "加拿大·温哥华",
    "yyz": "加拿大·多伦多",
    "lhr": "英国·伦敦",
    "fra": "德国·法兰克福",
    "ams": "荷兰·阿姆斯特丹",
    "cdg": "法国·巴黎",
    "zrh": "瑞士·苏黎世",
    "mad": "西班牙·马德里",
    "mil": "意大利·米兰",
    "waw": "波兰·华沙",
    "arn": "瑞典·斯德哥尔摩",
    "hel": "芬兰·赫尔辛基",
    "dxb": "阿联酋·迪拜",
    "bom": "印度·孟买",
    "del": "印度·德里",
    "gru": "巴西·圣保罗",
}

# 常见英文国家名与三位码归一化为两位 ISO 代码
COUNTRY_NAME_TO_CODE = {
    "china": "CN",
    "hong kong": "HK",
    "taiwan": "TW",
    "macao": "MO",
    "macau": "MO",
    "japan": "JP",
    "singapore": "SG",
    "south korea": "KR",
    "korea": "KR",
    "united states": "US",
    "united kingdom": "GB",
    "germany": "DE",
    "france": "FR",
    "netherlands": "NL",
    "canada": "CA",
    "australia": "AU",
    "india": "IN",
    "russia": "RU",
    "turkey": "TR",
    "türkiye": "TR",
    "malaysia": "MY",
    "thailand": "TH",
    "vietnam": "VN",
    "philippines": "PH",
    "indonesia": "ID",
    "switzerland": "CH",
    "sweden": "SE",
    "finland": "FI",
    "norway": "NO",
    "poland": "PL",
    "italy": "IT",
    "spain": "ES",
    "brazil": "BR",
    "argentina": "AR",
    "mexico": "MX",
    "united arab emirates": "AE",
}

ALPHA3_TO_ALPHA2 = {
    "CHN": "CN",
    "HKG": "HK",
    "TWN": "TW",
    "MAC": "MO",
    "JPN": "JP",
    "SGP": "SG",
    "KOR": "KR",
    "USA": "US",
    "GBR": "GB",
    "DEU": "DE",
    "FRA": "FR",
    "NLD": "NL",
    "CAN": "CA",
    "AUS": "AU",
    "IND": "IN",
    "RUS": "RU",
    "TUR": "TR",
    "MYS": "MY",
    "THA": "TH",
    "VNM": "VN",
    "PHL": "PH",
    "IDN": "ID",
    "CHE": "CH",
    "SWE": "SE",
    "FIN": "FI",
    "NOR": "NO",
    "POL": "PL",
    "ITA": "IT",
    "ESP": "ES",
    "BRA": "BR",
    "ARG": "AR",
    "MEX": "MX",
    "ARE": "AE",
}

GEMINI_RESTRICTED_CODES = {"CN", "HK", "MO", "RU", "BY", "KP", "IR", "SY", "CU"}
OPENAI_STATUS_URL = "https://ios.chat.openai.com/public-api/mobile/server_status/v1"
_CURL_BIN = shutil.which("curl.exe" if os.name == "nt" else "curl")


def _friendly_net_error(exc: Exception) -> str:
    if isinstance(exc, urllib.error.URLError) and isinstance(exc.reason, (FileNotFoundError, ssl.SSLError)):
        return "连接被代理拦截或重置（可能命中广告拦截规则或握手失败）"
    if isinstance(exc, FileNotFoundError):
        return "连接被代理拦截或重置（可能命中广告拦截规则）"
    return str(exc)


def normalize_country_code(val: str | None) -> str | None:
    if not val:
        return None
    s = val.strip()
    if re.fullmatch(r"[A-Za-z]{2}", s):
        return s.upper()
    if re.fullmatch(r"[A-Za-z]{3}", s):
        return ALPHA3_TO_ALPHA2.get(s.upper(), s.upper())
    return COUNTRY_NAME_TO_CODE.get(s.lower())


def build_opener(proxy: str | None = None):
    handlers = [urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())]
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return urllib.request.build_opener(*handlers)


def fetch_url(
    url: str,
    proxy: str | None = None,
    timeout: int = 35,
    method: str = "GET",
    data: bytes | None = None,
    extra_headers: dict | None = None,
) -> dict:
    opener = build_opener(proxy)
    headers = {
        "User-Agent": USER_AGENT,
        "Accept-Language": "en-US,en;q=0.9",
    }
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with opener.open(req, timeout=timeout) as resp:
            content = resp.read().decode("utf-8", errors="replace")
            return {
                "ok": True,
                "status": resp.status,
                "final_url": resp.geturl(),
                "body": content,
            }
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return {
            "ok": False,
            "status": exc.code,
            "final_url": exc.geturl(),
            "error": f"HTTP {exc.code}",
            "body": body,
        }
    except Exception as exc:
        return {"ok": False, "error": _friendly_net_error(exc)}


def fetch_url_fast(
    url: str,
    proxy: str | None = None,
    timeout: int = 8,
    extra_headers: dict | None = None,
) -> dict:
    """优先使用系统 curl 实现总耗时硬封顶（避免批量检测被重定向/慢流拖死），无 curl 时回退 urllib。"""
    if not _CURL_BIN:
        return fetch_url(url, proxy=proxy, timeout=timeout, extra_headers=extra_headers)
    cmd = [
        _CURL_BIN,
        "-sS",
        "-L",
        "--max-time",
        str(timeout),
        "-A",
        USER_AGENT,
        "-H",
        "Accept-Language: en-US,en;q=0.9",
        "-w",
        "\n__CURL_META__%{http_code}|%{url_effective}",
    ]
    if proxy:
        cmd += ["-x", proxy]
    if extra_headers:
        for k, v in extra_headers.items():
            cmd += ["-H", f"{k}: {v}"]
    cmd.append(url)
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout + 3,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"请求超过 {timeout}s 超时"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

    out = proc.stdout or ""
    marker = "\n__CURL_META__"
    status = None
    final_url = url
    body = out
    if marker in out:
        body, meta = out.rsplit(marker, 1)
        parts = meta.strip().split("|", 1)
        if parts and parts[0].isdigit():
            status = int(parts[0])
        if len(parts) > 1 and parts[1]:
            final_url = parts[1]

    if proc.returncode != 0:
        err = (proc.stderr or "").strip().splitlines()[-1] if proc.stderr else f"curl 退出码 {proc.returncode}"
        return {"ok": False, "status": status, "final_url": final_url, "error": err, "body": body}
    if status is not None and status >= 400:
        return {"ok": False, "status": status, "final_url": final_url, "error": f"HTTP {status}", "body": body}
    return {"ok": True, "status": status or 200, "final_url": final_url, "body": body}


def lookup_ip_geo(ip_addr: str | None, proxy: str | None, timeout: int) -> dict:
    """三级归属库兜底查询：ip-api.com (含风险属性) -> ipwho.is -> ipinfo.io，避免单源 502 导致未知地区。"""
    fields = "status,message,query,country,countryCode,regionName,city,isp,org,as,mobile,proxy,hosting"
    geo_url = (
        f"http://ip-api.com/json/{ip_addr}?lang=zh-CN&fields={fields}"
        if ip_addr
        else f"http://ip-api.com/json/?lang=zh-CN&fields={fields}"
    )
    geo_res = fetch_url(geo_url, proxy=proxy, timeout=min(timeout, 5))
    if geo_res.get("ok"):
        try:
            data = json.loads(geo_res["body"])
            if data.get("status") == "success":
                return {
                    "ok": True,
                    "ip": data.get("query") or ip_addr,
                    "country": data.get("country"),
                    "country_code": data.get("countryCode"),
                    "region": data.get("regionName"),
                    "city": data.get("city"),
                    "isp": data.get("isp") or data.get("org"),
                    "asn": data.get("as"),
                    "is_mobile": bool(data.get("mobile")),
                    "is_proxy": bool(data.get("proxy")),
                    "is_hosting": bool(data.get("hosting")),
                    "source": "ip-api.com",
                }
        except Exception:
            pass

    # 二级兜底：ipwho.is（免费 HTTPS，支持 IPv4/IPv6）
    ipwho_url = f"https://ipwho.is/{ip_addr}" if ip_addr else "https://ipwho.is/"
    ipwho_res = fetch_url(ipwho_url, proxy=proxy, timeout=min(timeout, 8))
    if ipwho_res.get("ok"):
        try:
            data = json.loads(ipwho_res["body"])
            if data.get("success") is True:
                conn = data.get("connection") or {}
                asn_val = f"AS{conn['asn']}" if conn.get("asn") else None
                org_val = conn.get("isp") or conn.get("org")
                asn_line = f"{asn_val} {org_val}".strip() if asn_val and org_val else (asn_val or org_val)
                return {
                    "ok": True,
                    "ip": data.get("ip") or ip_addr,
                    "country": data.get("country"),
                    "country_code": data.get("country_code"),
                    "region": data.get("region"),
                    "city": data.get("city"),
                    "isp": org_val,
                    "asn": asn_line,
                    "source": "ipwho.is",
                }
        except Exception:
            pass

    # 三级兜底：ipinfo.io
    ipinfo_url = f"https://ipinfo.io/{ip_addr}/json" if ip_addr else "https://ipinfo.io/json"
    ipinfo_res = fetch_url(ipinfo_url, proxy=proxy, timeout=min(timeout, 8))
    if ipinfo_res.get("ok"):
        try:
            data = json.loads(ipinfo_res["body"])
            if data.get("ip") or data.get("country"):
                cc = data.get("country")
                return {
                    "ok": True,
                    "ip": data.get("ip") or ip_addr,
                    "country": cc,
                    "country_code": cc,
                    "region": data.get("region"),
                    "city": data.get("city"),
                    "isp": data.get("org"),
                    "asn": data.get("org"),
                    "source": "ipinfo.io",
                }
        except Exception:
            pass

    if ip_addr:
        return {"ok": True, "ip": ip_addr}
    return {"ok": False, "error": geo_res.get("error", "常规地址库查询失败")}


def probe_current_ip(proxy: str | None, timeout: int) -> dict:
    ip_addr = None
    ipify_res = fetch_url("https://api.ipify.org?format=json", proxy=proxy, timeout=timeout)
    if ipify_res.get("ok"):
        try:
            ip_addr = json.loads(ipify_res["body"]).get("ip")
        except Exception:
            ip_addr = None
    res = lookup_ip_geo(ip_addr, proxy=proxy, timeout=timeout)
    if not res.get("ok") and ipify_res.get("error"):
        res["error"] = ipify_res["error"]
    return res


def probe_google_accounts(proxy: str | None, timeout: int) -> dict:
    """来自 vernette/ipregion：读取谷歌登录入口隐藏表单 region 字段。"""
    url = "https://accounts.google.com/v3/signin/identifier?flowName=GlifSetupAndroid"
    res = fetch_url(url, proxy=proxy, timeout=timeout)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error")}

    match = re.search(r'name="region"\s+value="([^"]*)"', res["body"])
    region = match.group(1).strip().upper() if match and match.group(1).strip() else None
    if not region:
        return {"ok": False, "error": "页面未包含 region 隐藏字段"}
    return {"ok": True, "region_code": region}


def probe_google_play(proxy: str | None, timeout: int) -> dict:
    """来自 lmc999/RegionRestrictionCheck：检测谷歌应用商店认定的国家/地区。"""
    res = fetch_url(
        "https://play.google.com/",
        proxy=proxy,
        timeout=timeout,
        extra_headers={
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error")}

    match = re.search(r'<div class="yVZQTb">([^<(]+)', res["body"])
    if not match:
        return {"ok": False, "error": "未从商店页脚解析到地区名称"}
    region_name = html.unescape(match.group(1).strip())
    return {
        "ok": True,
        "region_name": region_name,
        "country_code": normalize_country_code(region_name),
    }


def probe_google_gemini(proxy: str | None, timeout: int) -> dict:
    """来自 lmc999/RegionRestrictionCheck：读取谷歌大模型网页版的三位国家码与受限状态。"""
    res = fetch_url("https://gemini.google.com", proxy=proxy, timeout=timeout)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error")}

    body = res["body"]
    match = re.search(r',2,1,200,"([A-Z]{3})"', body)
    code3 = match.group(1) if match else None
    code2 = normalize_country_code(code3) if code3 else None

    body_lower = body.lower()
    explicit_unsupported = any(
        k in body_lower
        for k in (
            "not available in your country",
            "isn’t supported",
            "isn't supported",
            "bard_not_available",
        )
    )
    restricted = bool(explicit_unsupported or (code2 in GEMINI_RESTRICTED_CODES))
    if not code3 and not explicit_unsupported:
        return {"ok": False, "error": "未从页面解析到地区代码"}
    return {
        "ok": True,
        "region_code3": code3,
        "country_code": code2,
        "available": not restricted,
    }


def probe_youtube_sw_data(proxy: str | None, timeout: int) -> dict:
    """来自 vernette/ipregion + xia-66/ip_check：轻量读取影音地区、所见出口与 google.cn 送中特征。"""
    res = fetch_url("https://www.youtube.com/sw.js_data", proxy=proxy, timeout=timeout)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error")}

    raw = res["body"]
    has_google_cn = "www.google.cn" in raw
    if raw.startswith(")]}'"):
        raw = raw[4:]
    try:
        parsed = json.loads(raw.strip())
        slot = parsed[0][2][0][0]
        lang = slot[0] if len(slot) > 0 else None
        country_code = slot[1] if len(slot) > 1 else None
        seen_ip = slot[3] if len(slot) > 3 else None
        return {
            "ok": True,
            "lang": lang,
            "region_code": "CN" if has_google_cn else (country_code.upper() if isinstance(country_code, str) else None),
            "seen_ip": seen_ip if isinstance(seen_ip, str) and seen_ip else None,
            "has_google_cn": has_google_cn,
        }
    except Exception as exc:
        return {"ok": False, "error": f"解析 sw.js_data 失败: {exc}"}


def probe_youtube_premium(proxy: str | None, timeout: int) -> dict:
    """来自 vernette/ipregion：通过轻量 browse 接口检测影音会员可用性。"""
    payload = json.dumps(
        {
            "context": {
                "client": {
                    "clientName": "MWEB",
                    "clientVersion": "2.20261020.00.00",
                    "hl": "en",
                    "gl": "US",
                }
            },
            "browseId": "SPunlimited",
        }
    ).encode("utf-8")
    res = fetch_url(
        "https://www.youtube.com/youtubei/v1/browse",
        proxy=proxy,
        timeout=timeout,
        method="POST",
        data=payload,
        extra_headers={"Content-Type": "application/json"},
    )
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error")}

    available = "premiumPurchaseButtonRenderer" in res["body"]
    return {"ok": True, "premium_available": available}


def probe_googlevideo_cdn(proxy: str | None, timeout: int) -> dict:
    """来自 vernette/ipregion & lmc999：探测谷歌视频边缘节点与机场三字码。"""
    res = fetch_url(
        "https://redirector.googlevideo.com/report_mapping?di=no",
        proxy=proxy,
        timeout=timeout,
    )
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error")}

    line = res["body"].strip().splitlines()[0] if res["body"].strip() else ""
    match = re.search(r"(\S+)\s*=>\s*(\S+)", line)
    if not match:
        return {"ok": False, "error": f"未解析到节点映射: {line[:80]}"}

    seen_ip, node = match.group(1), match.group(2)
    iata_match = (
        re.match(r"^([a-z]{3})[0-9]", node)
        or re.match(r"^[a-z]+-([a-z]{3})[0-9]", node)
        or re.match(r"^[a-z]{2}([a-z]{3})[a-z]-[a-z0-9]+$", node)
    )
    iata = iata_match.group(1) if iata_match else None
    location = IATA_MAP.get(iata, None) if iata else None
    return {
        "ok": True,
        "seen_ip": seen_ip,
        "node": node,
        "iata": iata.upper() if iata else None,
        "location": location,
    }


def probe_google_maps_coords(proxy: str | None, timeout: int) -> dict:
    res = fetch_url("https://www.google.com/maps?hl=en", proxy=proxy, timeout=timeout)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error")}

    match = re.search(
        r"APP_INITIALIZATION_STATE=\[\[\[([0-9.\-]+),([0-9.\-]+),([0-9.\-]+)\]",
        res["body"],
    )
    if not match:
        return {"ok": False, "error": "未从页面解析到初始坐标"}

    lng = round(float(match.group(2)), 6)
    lat = round(float(match.group(3)), 6)
    return {
        "ok": True,
        "lat": lat,
        "lng": lng,
        "maps_url": f"https://www.google.com/maps?q={lat},{lng}",
    }


def probe_google_policies(proxy: str | None, timeout: int) -> dict:
    res = fetch_url("https://policies.google.com/terms?hl=en", proxy=proxy, timeout=timeout)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error")}

    body = res["body"]
    match = re.search(r"Country version:\s*</a>\s*([^<]+?)</p>", body, re.IGNORECASE)
    if not match:
        plain = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body)))
        match = re.search(r"Country version:\s*([A-Za-z0-9 ,.&()'/-]{2,50})", plain)
    country_version = html.unescape(match.group(1).strip()) if match else "未解析到"
    return {
        "ok": True,
        "country_version": country_version,
        "country_code": normalize_country_code(country_version),
        "final_url": res.get("final_url"),
    }


def probe_google_home(proxy: str | None, timeout: int) -> dict:
    res = fetch_url("https://www.google.com/?hl=en", proxy=proxy, timeout=timeout)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error"), "final_url": res.get("final_url")}

    body = res["body"]
    has_google_cn = "www.google.cn" in body
    footer_match = (
        re.search(r'<div[^>]*class="[^"]*(?:O3yKUb|uU7dJb)[^"]*"[^>]*>([^<]{2,40})</div>', body)
        or re.search(r'role="contentinfo"[^>]*>.*?<div[^>]*>([A-Za-z][A-Za-z \-&()]{1,35})</div>', body, re.S)
    )
    footer_country = html.unescape(footer_match.group(1).strip()) if footer_match else None
    return {
        "ok": True,
        "final_url": res.get("final_url"),
        "footer_country": footer_country,
        "country_code": normalize_country_code(footer_country),
        "has_google_cn": has_google_cn,
    }


def probe_google_search_captcha(proxy: str | None, timeout: int) -> dict:
    """来自 vernette/ipregion & lmc999：检测搜索风控（/sorry/、429 或异常流量拦截）。"""
    res = fetch_url(
        "https://www.google.com/search?q=cats",
        proxy=proxy,
        timeout=timeout,
        extra_headers={"Cookie": "SOCS=CAI"},
    )
    final_url = res.get("final_url", "")
    status = res.get("status")
    body_lower = res.get("body", "").lower()
    blocked_text = any(k in body_lower for k in ("unusual traffic from", "unaddressed abuse"))
    if "/sorry/" in final_url or status == 429 or blocked_text:
        return {"ok": True, "captcha": True, "status": status, "final_url": final_url}
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error"), "status": status}
    return {"ok": True, "captcha": False, "status": status, "final_url": final_url}


def probe_apple_gcc(proxy: str | None, timeout: int) -> dict:
    """来自 lmc999/RegionRestrictionCheck：苹果全球国家代码探针。"""
    res = fetch_url("https://gspe1-ssl.ls.apple.com/pep/gcc", proxy=proxy, timeout=timeout)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error")}
    code = res["body"].strip().upper()
    if not re.fullmatch(r"[A-Z]{2}", code):
        return {"ok": False, "error": f"返回格式异常: {code[:30]}"}
    return {"ok": True, "country_code": code}


def probe_onetrust_geo(proxy: str | None, timeout: int) -> dict:
    """来自 lmc999/RegionRestrictionCheck：商业合规库省/州级地理基准。"""
    res = fetch_url(
        "https://geolocation.onetrust.com/cookieconsentpub/v1/geo/location",
        proxy=proxy,
        timeout=timeout,
    )
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error")}

    body = res["body"]
    country_m = re.search(r'"country"\s*:\s*"([^"]+)"', body)
    state_m = re.search(r'"stateName"\s*:\s*"([^"]*)"', body)
    if not country_m:
        return {"ok": False, "error": "未解析到 country 字段"}
    return {
        "ok": True,
        "country_code": country_m.group(1).strip().upper(),
        "state_name": state_m.group(1).strip() if state_m and state_m.group(1).strip() else None,
    }


def probe_cloudflare_trace(proxy: str | None, timeout: int) -> dict:
    """来自 xykt/IPQuality & NoAnyLoc：边缘网络追踪探针。"""
    res = fetch_url("https://www.cloudflare.com/cdn-cgi/trace", proxy=proxy, timeout=timeout)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error")}

    kv = dict(line.split("=", 1) for line in res["body"].splitlines() if "=" in line)
    colo = kv.get("colo", "").upper() or None
    return {
        "ok": True,
        "ip": kv.get("ip"),
        "country_code": kv.get("loc", "").upper() or None,
        "colo": colo,
        "colo_location": IATA_MAP.get(colo.lower()) if colo else None,
        "warp": kv.get("warp"),
    }


def probe_openai_gate(proxy: str | None, timeout: int, fast: bool = False) -> dict:
    """校验 OpenAI 地区可用性门禁（受限地区通常返回 403，正常地区返回 200）。"""
    fetcher = fetch_url_fast if fast else fetch_url
    res = fetcher(OPENAI_STATUS_URL, proxy=proxy, timeout=timeout)
    status = res.get("status")
    body_low = (res.get("body") or "").lower()
    if res.get("ok") and status == 200 and "unsupported" not in body_low:
        return {"ok": True, "available": True, "status": status}
    if status in (403, 451) or "unsupported" in body_low or "country" in body_low:
        return {"ok": True, "available": False, "status": status}
    return {"ok": False, "available": False, "status": status, "error": res.get("error")}


def probe_node_compact(proxy: str, timeout: int = 8) -> dict:
    """面向批量节点审计的高并发硬限时探测（谷歌核心全线 + Cloudflare + OpenAI 门禁）。"""

    def _p_accounts():
        res = fetch_url_fast(
            "https://accounts.google.com/v3/signin/identifier?flowName=GlifSetupAndroid",
            proxy=proxy,
            timeout=timeout,
        )
        if not res.get("ok"):
            return {"ok": False, "error": res.get("error")}
        m = re.search(r'name="region"\s+value="([^"]*)"', res["body"])
        region = m.group(1).strip().upper() if m and m.group(1).strip() else None
        return {"ok": bool(region), "region_code": region, "error": None if region else "无 region 字段"}

    def _p_policies():
        res = fetch_url_fast("https://policies.google.com/terms?hl=en", proxy=proxy, timeout=timeout)
        if not res.get("ok"):
            return {"ok": False, "error": res.get("error")}
        body = res["body"]
        m = re.search(r"Country version:\s*</a>\s*([^<]+?)</p>", body, re.I)
        if not m:
            plain = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body)))
            m = re.search(r"Country version:\s*([A-Za-z0-9 ,.&()'/-]{2,50})", plain)
        ver = html.unescape(m.group(1).strip()) if m else None
        return {
            "ok": bool(ver),
            "country_version": ver,
            "country_code": normalize_country_code(ver) if ver else None,
            "error": None if ver else "未解析到条款版本",
        }

    def _p_play():
        res = fetch_url_fast("https://play.google.com/", proxy=proxy, timeout=timeout)
        if not res.get("ok"):
            return {"ok": False, "error": res.get("error")}
        m = re.search(r'<div class="yVZQTb">([^<(]+)', res["body"])
        if not m:
            return {"ok": False, "error": "未解析到商店地区"}
        name = html.unescape(m.group(1).strip())
        return {"ok": True, "region_name": name, "country_code": normalize_country_code(name)}

    def _p_gemini():
        res = fetch_url_fast("https://gemini.google.com", proxy=proxy, timeout=timeout)
        if not res.get("ok"):
            return {"ok": False, "error": res.get("error")}
        body = res["body"]
        m = re.search(r',2,1,200,"([A-Z]{3})"', body)
        code3 = m.group(1) if m else None
        code2 = normalize_country_code(code3) if code3 else None
        low = body.lower()
        unsupported = any(
            k in low
            for k in ("not available in your country", "isn’t supported", "isn't supported", "bard_not_available")
        )
        if not code3 and not unsupported:
            return {"ok": False, "error": "未解析到 Gemini 地区"}
        restricted = bool(unsupported or (code2 in GEMINI_RESTRICTED_CODES))
        return {"ok": True, "region_code3": code3, "country_code": code2, "available": not restricted}

    def _p_yt_sw():
        res = fetch_url_fast("https://www.youtube.com/sw.js_data", proxy=proxy, timeout=timeout)
        if not res.get("ok"):
            return {"ok": False, "error": res.get("error")}
        raw = res["body"]
        has_cn = "www.google.cn" in raw
        if raw.startswith(")]}'"):
            raw = raw[4:]
        try:
            slot = json.loads(raw.strip())[0][2][0][0]
            cc = slot[1] if len(slot) > 1 and isinstance(slot[1], str) else None
            seen_ip = slot[3] if len(slot) > 3 and isinstance(slot[3], str) else None
            return {
                "ok": True,
                "region_code": "CN" if has_cn else (cc.upper() if cc else None),
                "seen_ip": seen_ip,
                "has_google_cn": has_cn,
            }
        except Exception as exc:
            return {"ok": False, "error": f"解析失败: {exc}"}

    def _p_home():
        res = fetch_url_fast("https://www.google.com/?hl=en", proxy=proxy, timeout=timeout)
        if not res.get("ok"):
            return {"ok": False, "error": res.get("error")}
        body = res["body"]
        has_cn = "www.google.cn" in body
        m = (
            re.search(r'<div[^>]*class="[^"]*(?:O3yKUb|uU7dJb)[^"]*"[^>]*>([^<]{2,40})</div>', body)
            or re.search(r'role="contentinfo"[^>]*>.*?<div[^>]*>([A-Za-z][A-Za-z \-&()]{1,35})</div>', body, re.S)
        )
        footer = html.unescape(m.group(1).strip()) if m else None
        return {
            "ok": True,
            "footer_country": footer,
            "country_code": normalize_country_code(footer),
            "has_google_cn": has_cn,
        }

    def _p_cf():
        res = fetch_url_fast("https://www.cloudflare.com/cdn-cgi/trace", proxy=proxy, timeout=timeout)
        if not res.get("ok"):
            return {"ok": False, "error": res.get("error")}
        kv = dict(line.split("=", 1) for line in res["body"].splitlines() if "=" in line)
        return {
            "ok": True,
            "ip": kv.get("ip"),
            "country_code": kv.get("loc", "").upper() or None,
            "colo": kv.get("colo", "").upper() or None,
        }

    tasks = {
        "accounts": _p_accounts,
        "policies": _p_policies,
        "play": _p_play,
        "gemini": _p_gemini,
        "youtube_sw": _p_yt_sw,
        "google_home": _p_home,
        "cloudflare": _p_cf,
        "openai": lambda: probe_openai_gate(proxy, timeout, fast=True),
    }

    res = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(tasks)) as ex:
        futs = {ex.submit(fn): key for key, fn in tasks.items()}
        for f in concurrent.futures.as_completed(futs):
            k = futs[f]
            try:
                res[k] = f.result()
            except Exception as exc:
                res[k] = {"ok": False, "error": str(exc)}

    acc_cc = res["accounts"].get("region_code") if res["accounts"].get("ok") else None
    pol_cc = res["policies"].get("country_code") if res["policies"].get("ok") else None
    play_cc = res["play"].get("country_code") if res["play"].get("ok") else None
    gem_cc = res["gemini"].get("country_code") if res["gemini"].get("ok") else None
    gem_ok = bool(res["gemini"].get("available")) if res["gemini"].get("ok") else None
    yt_cc = res["youtube_sw"].get("region_code") if res["youtube_sw"].get("ok") else None
    yt_cn = bool(res["youtube_sw"].get("has_google_cn")) if res["youtube_sw"].get("ok") else False
    home_cc = res["google_home"].get("country_code") if res["google_home"].get("ok") else None
    home_cn = bool(res["google_home"].get("has_google_cn")) if res["google_home"].get("ok") else False
    cf_cc = res["cloudflare"].get("country_code") if res["cloudflare"].get("ok") else None
    oai_ok = bool(res["openai"].get("available")) if res["openai"].get("ok") else None
    seen_ip = res["youtube_sw"].get("seen_ip") if res["youtube_sw"].get("ok") else None

    reasons = []
    if not any([acc_cc, pol_cc, gem_cc, yt_cc, cf_cc]):
        verdict = "ERROR"
        reasons.append("所有核心探针均超时或连接失败")
    elif acc_cc == "CN" or pol_cc == "CN" or yt_cn or home_cn or gem_cc == "CN":
        verdict = "PARTIAL_CN"
        if acc_cc == "CN":
            reasons.append("登录系统=CN")
        if pol_cc == "CN":
            reasons.append("服务条款=CN")
        if gem_cc == "CN":
            reasons.append("Gemini=CN")
        if yt_cn or home_cn:
            reasons.append("命中 google.cn")
        if oai_ok is False:
            reasons.append("OpenAI受限")
    elif (
        (acc_cc in GEMINI_RESTRICTED_CODES)
        or (pol_cc in GEMINI_RESTRICTED_CODES)
        or (yt_cc in GEMINI_RESTRICTED_CODES)
        or (gem_ok is False)
        or (oai_ok is False)
    ):
        verdict = "RESTRICTED"
        if acc_cc in GEMINI_RESTRICTED_CODES:
            reasons.append(f"登录={acc_cc}")
        if pol_cc in GEMINI_RESTRICTED_CODES:
            reasons.append(f"条款={pol_cc}")
        if gem_ok is False:
            reasons.append(f"Gemini受限({gem_cc or '?'})")
        if oai_ok is False:
            reasons.append("OpenAI受限")
    else:
        core_present = [x for x in (acc_cc, pol_cc, gem_cc, yt_cc) if x]
        missing = [
            label
            for label, val in (("登录", acc_cc), ("条款", pol_cc), ("Gemini", gem_cc), ("影音", yt_cc), ("OpenAI", oai_ok))
            if val is None
        ]
        if missing:
            verdict = "INCOMPLETE"
            reasons.append("部分项超时: " + "/".join(missing))
        else:
            unique_core = sorted(set(core_present))
            if len(unique_core) == 1 and oai_ok is True and gem_ok is True:
                verdict = "CLEAN"
                reasons.append(f"全线一致({unique_core[0]})且AI全通")
            else:
                verdict = "SPLIT"
                reasons.append("谷歌多线国家分裂: " + "/".join(unique_core))

    return {
        "verdict": verdict,
        "reasons": reasons,
        "cf_loc": cf_cc,
        "cf_ip": res["cloudflare"].get("ip") if res["cloudflare"].get("ok") else None,
        "google_seen_ip": seen_ip,
        "accounts": acc_cc,
        "policies": pol_cc,
        "play": play_cc,
        "gemini": gem_cc,
        "gemini_available": gem_ok,
        "youtube": yt_cc,
        "home": home_cc,
        "openai_available": oai_ok,
        "raw": res,
    }


def build_summary(results: dict) -> dict:
    """汇总谷歌全系 7 条业务线的国家判定，识别分裂、送中、风险属性与多出口轮换。"""
    google_checks = {}
    if results["google_accounts"].get("ok") and results["google_accounts"].get("region_code"):
        google_checks["谷歌登录系统"] = results["google_accounts"]["region_code"]
    if results["policies"].get("ok") and results["policies"].get("country_code"):
        google_checks["服务条款"] = results["policies"]["country_code"]
    if results["google_play"].get("ok") and results["google_play"].get("country_code"):
        google_checks["谷歌应用商店"] = results["google_play"]["country_code"]
    if results["google_gemini"].get("ok") and results["google_gemini"].get("country_code"):
        google_checks["谷歌大模型"] = results["google_gemini"]["country_code"]
    if results["youtube_sw"].get("ok") and results["youtube_sw"].get("region_code"):
        google_checks["影音服务"] = results["youtube_sw"]["region_code"]
    if results["google_home"].get("ok") and results["google_home"].get("country_code"):
        google_checks["谷歌搜索首页"] = results["google_home"]["country_code"]

    unique_codes = sorted(set(google_checks.values()))
    consistent = len(unique_codes) == 1
    login_code = google_checks.get("谷歌登录系统")

    v4_ip = results["public_ip"].get("ip") if results["public_ip"].get("ok") else None
    google_seen_ip = results.get("google_seen_ip", {}).get("ip")
    cf_ip = results["cloudflare"].get("ip") if results["cloudflare"].get("ok") else None

    seen_ips = {ip for ip in (v4_ip, google_seen_ip, cf_ip) if ip}
    dual_exit = bool(v4_ip and google_seen_ip and v4_ip != google_seen_ip)
    rotating_pool = bool(v4_ip and cf_ip and v4_ip != cf_ip and ":" not in v4_ip and ":" not in cf_ip)

    warnings = []
    if login_code == "CN":
        warnings.append("谷歌账号登录系统已将当前出口判定为 CN（中国），登录验证极易触发国内位置或异地风控。")
    if results["google_gemini"].get("ok") and not results["google_gemini"].get("available"):
        warnings.append(
            f"谷歌大模型当前判定为 {results['google_gemini'].get('country_code') or results['google_gemini'].get('region_code3')}，属于受限地区（不可用）。"
        )
    if not consistent and len(unique_codes) > 1:
        detail = "、".join(f"{k}={v}" for k, v in google_checks.items())
        warnings.append(f"谷歌内部业务线判定分裂（{detail}），典型表现为局部送中、代理规则分流或多出口轮换。")
    if dual_exit:
        proto = "IPv6" if ":" in google_seen_ip else "另一条 IPv4"
        warnings.append(
            f"谷歌实际看到的出口（{google_seen_ip}，{proto}）与常规参考出口（{v4_ip}）不同，排查送中请以谷歌所见出口为准。"
        )
    if rotating_pool:
        warnings.append(f"检测到多出口负载均衡池（参考出口 {v4_ip}，边缘探针出口 {cf_ip}），不同请求可能落到不同出口导致地区抖动。")

    ref_geo = results.get("google_seen_ip") if results.get("google_seen_ip", {}).get("ok") else results["public_ip"]
    if ref_geo.get("ok") and (ref_geo.get("is_hosting") or ref_geo.get("is_proxy")):
        flags = []
        if ref_geo.get("is_hosting"):
            flags.append("机房托管段")
        if ref_geo.get("is_proxy"):
            flags.append("已知代理出口")
        warnings.append(f"出口属性标记为【{' + '.join(flags)}】，谷歌搜索底栏可能降级为仅显示国家，且风控敏感度高于住宅宽带。")
    if results["google_search"].get("ok") and results["google_search"].get("captcha"):
        warnings.append("当前出口在谷歌搜索已触发人机验证（/sorry/ 或 429），说明该出口纯净度偏低。")

    return {
        "per_service_codes": google_checks,
        "unique_codes": unique_codes,
        "consistent": consistent,
        "dual_exit": dual_exit,
        "rotating_pool": rotating_pool,
        "distinct_ips": sorted(seen_ips),
        "warnings": warnings,
    }


def compare_and_save_state(results: dict, enable_state: bool = True) -> dict:
    """来自 xia-66/ip_check 思路：记录本地状态快照，自动对比上次检测结果发现归属漂移。"""
    current_snapshot = {
        "常规出口": results["public_ip"].get("ip") if results["public_ip"].get("ok") else None,
        "谷歌所见出口": results.get("google_seen_ip", {}).get("ip") if results.get("google_seen_ip", {}).get("ok") else None,
        **results.get("summary", {}).get("per_service_codes", {}),
    }
    if not enable_state:
        return {"enabled": False, "first_run": False, "changes": []}

    prev_snapshot = None
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                prev_snapshot = json.load(f)
        except Exception:
            prev_snapshot = None

    changes = []
    if isinstance(prev_snapshot, dict):
        all_keys = list(dict.fromkeys(list(prev_snapshot.keys()) + list(current_snapshot.keys())))
        for key in all_keys:
            old_val = prev_snapshot.get(key)
            new_val = current_snapshot.get(key)
            if old_val != new_val:
                changes.append({"field": key, "old": old_val, "new": new_val})

    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(current_snapshot, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

    return {
        "enabled": True,
        "first_run": prev_snapshot is None,
        "changes": changes,
    }


def run_no_key_probe(proxy: str | None = None, timeout: int = 35, track_state: bool = True) -> dict:
    tasks = {
        "public_ip": probe_current_ip,
        "google_accounts": probe_google_accounts,
        "google_play": probe_google_play,
        "google_gemini": probe_google_gemini,
        "youtube_sw": probe_youtube_sw_data,
        "youtube_premium": probe_youtube_premium,
        "googlevideo_cdn": probe_googlevideo_cdn,
        "policies": probe_google_policies,
        "google_maps": probe_google_maps_coords,
        "google_home": probe_google_home,
        "google_search": probe_google_search_captcha,
        "apple_gcc": probe_apple_gcc,
        "onetrust": probe_onetrust_geo,
        "cloudflare": probe_cloudflare_trace,
        "openai": probe_openai_gate,
    }
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(tasks)) as executor:
        future_map = {executor.submit(fn, proxy, timeout): key for key, fn in tasks.items()}
        for future in concurrent.futures.as_completed(future_map):
            key = future_map[future]
            try:
                results[key] = future.result()
            except Exception as exc:
                results[key] = {"ok": False, "error": str(exc)}

    seen_ip = (
        (results["youtube_sw"].get("seen_ip") if results["youtube_sw"].get("ok") else None)
        or (results["googlevideo_cdn"].get("seen_ip") if results["googlevideo_cdn"].get("ok") else None)
    )
    v4_ip = results["public_ip"].get("ip") if results["public_ip"].get("ok") else None
    if seen_ip and seen_ip != v4_ip:
        results["google_seen_ip"] = lookup_ip_geo(seen_ip, proxy=proxy, timeout=min(timeout, 12))
    elif seen_ip:
        results["google_seen_ip"] = results["public_ip"]
    else:
        results["google_seen_ip"] = {"ok": False, "error": "未能从谷歌响应中读取实际来源地址"}

    results["summary"] = build_summary(results)
    results["state_diff"] = compare_and_save_state(results, enable_state=track_state)
    return results


def _format_geo_line(info: dict) -> str:
    loc_parts = []
    for val in (info.get("country"), info.get("region"), info.get("city")):
        if val and val not in loc_parts:
            loc_parts.append(val)
    loc = " / ".join(loc_parts) if loc_parts else "未知地区"
    cc = f" ({info['country_code']})" if info.get("country_code") else ""
    org = info.get("asn") or info.get("isp")
    return f"{loc}{cc}" + (f" | {org}" if org else "")


def _format_attr_tags(info: dict) -> str:
    if "is_hosting" not in info:
        return "属性未知"
    tags = []
    if info.get("is_hosting"):
        tags.append("机房托管")
    if info.get("is_proxy"):
        tags.append("代理出口")
    if info.get("is_mobile"):
        tags.append("移动蜂窝")
    return " / ".join(tags) if tags else "常规宽带(未标代理/机房)"


def print_result(results: dict) -> None:
    print("=" * 70)
    print("【方案 3】谷歌全系免密钥深度体检报告（并发无痕模式）")
    print("=" * 70)

    # 1. 出口档案与风险属性
    print("[1. 出口档案、风险属性与双栈对照]")
    ip_info = results["public_ip"]
    if ip_info.get("ok"):
        print(f"常规参考出口     : {ip_info['ip']}  [{_format_attr_tags(ip_info)}]")
        print(f"常规库归属/网络  : {_format_geo_line(ip_info)}")
    else:
        print(f"常规参考出口     : 获取失败 ({ip_info.get('error')})")

    seen_info = results.get("google_seen_ip", {})
    if seen_info.get("ok"):
        if ip_info.get("ok") and seen_info.get("ip") == ip_info.get("ip"):
            print(f"谷歌实际所见出口 : {seen_info['ip']}（与常规参考出口一致）")
        else:
            proto = "IPv6" if ":" in str(seen_info.get("ip", "")) else "IPv4"
            print(f"谷歌实际所见出口 : {seen_info['ip']}（实际走 {proto} | {_format_attr_tags(seen_info)}）")
            print(f"所见出口常规归属 : {_format_geo_line(seen_info)}")

    # 2. 谷歌全系 7 大业务线判定
    print("\n[2. 谷歌全系各业务线实际判定]")
    acc = results["google_accounts"]
    if acc.get("ok"):
        tag = " [高危: 已标为中国]" if acc["region_code"] == "CN" else ""
        print(f"谷歌登录系统判定 : {acc['region_code']}{tag}  (accounts.google.com)")
    else:
        print(f"谷歌登录系统判定 : 失败 ({acc.get('error')})")

    pol = results["policies"]
    if pol.get("ok"):
        cc_str = f" ({pol['country_code']})" if pol.get("country_code") else ""
        print(f"服务条款国家版本 : {pol['country_version']}{cc_str}")
    else:
        print(f"服务条款国家版本 : 失败 ({pol.get('error')})")

    play = results["google_play"]
    if play.get("ok"):
        cc_str = f" ({play['country_code']})" if play.get("country_code") else ""
        print(f"谷歌应用商店地区 : {play['region_name']}{cc_str}")
    else:
        print(f"谷歌应用商店地区 : 失败 ({play.get('error')})")

    gem = results["google_gemini"]
    if gem.get("ok"):
        code_disp = gem.get("country_code") or gem.get("region_code3") or "未知"
        raw3 = f" / 原码={gem['region_code3']}" if gem.get("region_code3") else ""
        avail_str = "可用" if gem.get("available") else "受限(不可用)"
        print(f"谷歌大模型判定   : {code_disp}{raw3} | 状态: {avail_str}")
    else:
        print(f"谷歌大模型判定   : 失败 ({gem.get('error')})")

    yt_sw = results["youtube_sw"]
    yt_prem = results["youtube_premium"]
    if yt_sw.get("ok"):
        prem_str = (
            "支持"
            if yt_prem.get("ok") and yt_prem.get("premium_available")
            else ("不支持/受限" if yt_prem.get("ok") else f"检测失败({yt_prem.get('error')})")
        )
        lang_str = f" / 默认语言={yt_sw['lang']}" if yt_sw.get("lang") else ""
        cn_str = " [命中 google.cn]" if yt_sw.get("has_google_cn") else ""
        print(f"影音服务地区(GL) : {yt_sw.get('region_code')}{lang_str}{cn_str} | 会员服务: {prem_str}")
    else:
        print(f"影音服务地区(GL) : 失败 ({yt_sw.get('error')})")

    cdn = results["googlevideo_cdn"]
    if cdn.get("ok"):
        iata_str = f" -> 机房 {cdn['iata']}" if cdn.get("iata") else ""
        loc_str = f"（{cdn['location']}）" if cdn.get("location") else ""
        print(f"视频边缘机房节点 : {cdn['node']}{iata_str}{loc_str}")
    else:
        print(f"视频边缘机房节点 : 失败 ({cdn.get('error')})")

    gh = results["google_home"]
    gs = results["google_search"]
    if gh.get("ok"):
        captcha_str = (
            "已触发人机验证(/sorry)"
            if gs.get("ok") and gs.get("captcha")
            else ("正常无验证" if gs.get("ok") else f"验证状态未知({gs.get('error')})")
        )
        footer = gh.get("footer_country") or "未解析到"
        print(f"谷歌搜索首页判定 : 页脚地区={footer} | 搜索风控: {captcha_str}")
    else:
        print(f"谷歌搜索首页判定 : 失败 ({gh.get('error')})")

    gm = results["google_maps"]
    if gm.get("ok"):
        print(f"谷歌地图初始坐标 : 纬度={gm['lat']}, 经度={gm['lng']}")
        print(f"地图定位直达链接 : {gm['maps_url']}")
    else:
        print(f"谷歌地图初始坐标 : 失败 ({gm.get('error')})")

    # 3. 跨大厂独立基准对照
    print("\n[3. 跨大厂独立基准对照（验证是否为谷歌单独偏移）]")
    apple = results["apple_gcc"]
    if apple.get("ok"):
        print(f"苹果全球国家探针 : {apple['country_code']}")
    else:
        print(f"苹果全球国家探针 : 失败 ({apple.get('error')})")

    cf = results["cloudflare"]
    if cf.get("ok"):
        colo_loc = f"（{cf['colo_location']}）" if cf.get("colo_location") else ""
        print(
            f"边缘网络追踪     : 地区={cf.get('country_code')} | 机房={cf.get('colo')}{colo_loc} | "
            f"出口={cf.get('ip')} | 隧道={cf.get('warp')}"
        )
    else:
        print(f"边缘网络追踪     : 失败 ({cf.get('error')})")

    ot = results["onetrust"]
    if ot.get("ok"):
        st_str = f" / {ot['state_name']}" if ot.get("state_name") else ""
        print(f"商业合规地理库   : {ot['country_code']}{st_str}")
    else:
        print(f"商业合规地理库   : 失败 ({ot.get('error')})")

    oai = results.get("openai", {})
    if oai.get("ok"):
        oai_str = "可用 (HTTP 200)" if oai.get("available") else f"受限/不可用 (HTTP {oai.get('status')})"
        print(f"OpenAI 地区门禁  : {oai_str}")
    elif oai:
        print(f"OpenAI 地区门禁  : 检测失败 ({oai.get('error')})")

    # 4. 综合体检结论与历史变动对比
    summary = results.get("summary", {})
    print("\n[4. 综合体检结论与历史变动对比]")
    codes = summary.get("unique_codes", [])
    if summary.get("consistent") and codes:
        print(f"谷歌全系一致性   : 高度一致，全部业务线均判定为 {codes[0]}")
    elif codes:
        print(f"谷歌全系一致性   : 存在分裂（检测到多个地区: {', '.join(codes)}）")
    else:
        print("谷歌全系一致性   : 有效样本不足，请检查网络或代理设置")

    warnings = summary.get("warnings", [])
    if warnings:
        print("重点风险提示     :")
        for w in warnings:
            print(f"  - {w}")
    else:
        print("重点风险提示     : 未发现明显送中、受限或人机验证异常。")

    diff = results.get("state_diff", {})
    if diff.get("enabled"):
        if diff.get("first_run"):
            print("历史变动对比     : 已记录本次检测快照（下次运行将自动对比归属变动）。")
        elif diff.get("changes"):
            print("历史变动对比     : 检测到出口或谷歌归属与上次运行不同:")
            for c in diff["changes"]:
                print(f"  - {c['field']}: {c['old']} -> {c['new']}")
        else:
            print("历史变动对比     : 与上次检测状态完全一致，无归属漂移。")

    print("-" * 70)
    print("提示：无痕打开 https://www.google.com/ncr 搜索本地词（如 weather）可进一步核验位置；")
    print("      但机房/共享代理出口因定位置信度较低，搜索页底栏常仅显示国家而非城市，")
    print("      此时可参考上方谷歌地图初始坐标，或通过方案 1 / 方案 2 查看底层城市与误差半径。")


def main() -> int:
    parser = argparse.ArgumentParser(description="免密钥并发深度检测当前出口在谷歌全系与跨大厂的归属地及属性")
    parser.add_argument(
        "--proxy",
        default=os.environ.get("CHECK_PROXY", "").strip() or None,
        help="可选代理地址，例如 http://127.0.0.1:7890（不填则自动沿用系统代理）",
    )
    parser.add_argument("--timeout", type=int, default=35, help="单次请求超时秒数，默认 35")
    parser.add_argument("--json", action="store_true", dest="as_json", help="以标准结构化数据格式输出结果")
    parser.add_argument("--no-state", action="store_true", help="禁用本地历史快照比对与写入")
    args = parser.parse_args()

    if not args.as_json:
        print("正在并发探测谷歌全系与跨大厂基准服务，请稍候...", flush=True)
    results = run_no_key_probe(
        proxy=args.proxy,
        timeout=args.timeout,
        track_state=not args.as_json and not args.no_state,
    )
    if args.as_json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print_result(results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
