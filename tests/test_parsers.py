"""纯函数探针解析器离线单测。"""

from google_ip_check.probes.parsers import (
    parse_accounts_region,
    parse_apple_gcc,
    parse_cloudflare_trace,
    parse_gemini_region,
    parse_google_home,
    parse_google_maps_coords,
    parse_googlevideo_cdn,
    parse_onetrust_geo,
    parse_openai_gate,
    parse_play_region,
    parse_policies_country,
    parse_search_captcha,
    parse_youtube_premium,
    parse_youtube_sw_data,
)


def test_parse_accounts_region():
    assert parse_accounts_region('<input name="region" value="us">') == {"ok": True, "region_code": "US"}
    assert parse_accounts_region("<html>no field</html>")["ok"] is False


def test_parse_policies_country():
    html = '<p><a href="/terms">Country version:</a> United States</p>'
    res = parse_policies_country(html)
    assert res["ok"] is True
    assert res["country_code"] == "US"


def test_parse_play_region():
    res = parse_play_region('<div class="yVZQTb">Japan (English)</div>')
    assert res == {"ok": True, "region_name": "Japan", "country_code": "JP"}


def test_parse_gemini_region():
    ok_res = parse_gemini_region('[null,2,1,200,"USA"]')
    assert ok_res == {"ok": True, "region_code3": "USA", "country_code": "US", "available": True}
    cn_res = parse_gemini_region('[null,2,1,200,"CHN"]')
    assert cn_res["available"] is False
    msg_res = parse_gemini_region("Gemini is not available in your country")
    assert msg_res["available"] is False


def test_parse_youtube_sw_data_normal_and_cn():
    raw = ')]}\'\n[[null,null,[["en","SG",null,"203.0.113.10"]]]]'
    # 实际 sw.js_data 结构为 parsed[0][2][0][0]
    raw_real = ')]}\'\n[[null,null,[[["en","SG",null,"203.0.113.10"]]]]]'
    assert parse_youtube_sw_data(raw)["ok"] is False
    res = parse_youtube_sw_data(raw_real)
    assert res["ok"] is True
    assert res["region_code"] == "SG"
    assert res["seen_ip"] == "203.0.113.10"
    assert res["has_google_cn"] is False

    cn_raw = ')]}\'\n[[null,null,[[["zh","US",null,"198.51.100.2","https://www.google.cn"]]]]]'
    cn_res = parse_youtube_sw_data(cn_raw)
    assert cn_res["region_code"] == "CN"
    assert cn_res["has_google_cn"] is True


def test_parse_youtube_premium_and_cdn():
    assert parse_youtube_premium("has premiumPurchaseButtonRenderer")["premium_available"] is True
    assert parse_youtube_premium("nope")["premium_available"] is False
    cdn = parse_googlevideo_cdn("203.0.113.9 => hkg07s38")
    assert cdn["ok"] is True
    assert cdn["seen_ip"] == "203.0.113.9"
    assert cdn["iata"] == "HKG"
    assert cdn["location"] == "中国香港"


def test_parse_maps_home_search_and_external():
    maps = parse_google_maps_coords("APP_INITIALIZATION_STATE=[[[12000,-122.4194155,37.7749295]")
    assert maps["ok"] is True and maps["lat"] == round(37.7749295, 6) and maps["lng"] == round(-122.4194155, 6)

    home = parse_google_home('<div class="uU7dJb">Singapore</div>')
    assert home["country_code"] == "SG" and home["has_google_cn"] is False
    assert parse_google_home("https://www.google.cn")["has_google_cn"] is True

    assert parse_search_captcha(True, "https://www.google.com/sorry/index", 429, "")["captcha"] is True
    assert parse_search_captcha(True, "https://www.google.com/search?q=cats", 200, "ok")["captcha"] is False

    assert parse_apple_gcc("sg\n") == {"ok": True, "country_code": "SG"}
    assert parse_onetrust_geo('{"country":"US","stateName":"California"}')["state_name"] == "California"
    cf = parse_cloudflare_trace("ip=198.51.100.7\nloc=JP\ncolo=NRT\nwarp=off\n")
    assert cf["country_code"] == "JP" and cf["colo"] == "NRT" and cf["colo_location"] == "日本·东京(成田)"
    assert parse_openai_gate(True, 200, '{"status":"normal"}')["available"] is True
    assert parse_openai_gate(False, 403, "unsupported_country")["available"] is False
