"""探针常量与国家码映射表（单一维护点）。"""

from __future__ import annotations

import os
import re

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

# 可通过环境变量覆写，避免硬编码过期版本号
YOUTUBE_MWEB_CLIENT_VERSION = os.environ.get("GIP_YOUTUBE_CLIENT_VERSION", "2.20250301.00.00")

OPENAI_STATUS_URL = "https://ios.chat.openai.com/public-api/mobile/server_status/v1"
MAPS_GEOLOCATION_ENDPOINT = "https://www.googleapis.com/geolocation/v1/geolocate"

GEMINI_RESTRICTED_CODES = frozenset({"CN", "HK", "MO", "RU", "BY", "KP", "IR", "SY", "CU"})

INFO_NODE_PATTERN = re.compile(
    r"剩余|流量|到期|重置|官网|建议|套餐|过期|有效|网址|客服|通知|群组|频道|订阅|更新|"
    r"Traffic|Expire|Reset|Website|Notice|Status",
    re.I,
)

IATA_MAP: dict[str, str] = {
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

COUNTRY_NAME_TO_CODE: dict[str, str] = {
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

ALPHA3_TO_ALPHA2: dict[str, str] = {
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


def normalize_country_code(val: str | None) -> str | None:
    if not val:
        return None
    s = val.strip()
    if re.fullmatch(r"[A-Za-z]{2}", s):
        return s.upper()
    if re.fullmatch(r"[A-Za-z]{3}", s):
        return ALPHA3_TO_ALPHA2.get(s.upper(), s.upper())
    return COUNTRY_NAME_TO_CODE.get(s.lower())
