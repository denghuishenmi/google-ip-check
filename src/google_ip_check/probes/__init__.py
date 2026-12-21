"""统一异步探针包（单出口深度体检与 Clash 批量检测共用同一套实现）。"""

from .client import create_async_client
from .external import (
    lookup_ip_geo,
    probe_apple_gcc,
    probe_cloudflare_trace,
    probe_current_ip,
    probe_onetrust_geo,
    probe_openai_gate,
)
from .extras import check_via_appengine, check_via_maps_geolocation
from .google import (
    probe_google_accounts,
    probe_google_gemini,
    probe_google_home,
    probe_google_maps_coords,
    probe_google_play,
    probe_google_policies,
    probe_google_search_captcha,
    probe_googlevideo_cdn,
    probe_youtube_premium,
    probe_youtube_sw_data,
)

__all__ = [
    "check_via_appengine",
    "check_via_maps_geolocation",
    "create_async_client",
    "lookup_ip_geo",
    "probe_apple_gcc",
    "probe_cloudflare_trace",
    "probe_current_ip",
    "probe_google_accounts",
    "probe_google_gemini",
    "probe_google_home",
    "probe_google_maps_coords",
    "probe_google_play",
    "probe_google_policies",
    "probe_google_search_captcha",
    "probe_googlevideo_cdn",
    "probe_onetrust_geo",
    "probe_openai_gate",
    "probe_youtube_premium",
    "probe_youtube_sw_data",
]
