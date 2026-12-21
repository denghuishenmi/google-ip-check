"""统一评级规则、共享谷歌出口聚类与单出口综合汇总（消除旧版口径分裂）。"""

from __future__ import annotations

import ipaddress
from typing import Any

from ..clash.script_writer import build_whitelist_regex
from ..models import (
    VERDICT_META,
    BatchCounts,
    NodeResult,
    ProbeOutcome,
    SharedCluster,
    SingleProbeSummary,
    Verdict,
)
from ..probes.constants import GEMINI_RESTRICTED_CODES


def _is_ipv6(ip_val: str | None) -> bool:
    if not ip_val:
        return False
    try:
        return isinstance(ipaddress.ip_address(ip_val.strip()), ipaddress.IPv6Address)
    except ValueError:
        return ":" in ip_val


def _same_ip_family(ip_a: str | None, ip_b: str | None) -> bool:
    if not ip_a or not ip_b:
        return False
    return _is_ipv6(ip_a) == _is_ipv6(ip_b)


def evaluate_node_probes(
    node_name: str,
    delay_ms: int | None,
    raw_probes: dict[str, dict[str, Any]],
) -> NodeResult:
    """统一批量节点评级（含已确认的 Play/Home CN 红线 + home_cc 受限 + Play/Home 非阻塞提示）。"""
    acc = raw_probes.get("accounts", {})
    pol = raw_probes.get("policies", {})
    play = raw_probes.get("play", {})
    gem = raw_probes.get("gemini", {})
    yt = raw_probes.get("youtube_sw", {})
    home = raw_probes.get("google_home", {})
    cf = raw_probes.get("cloudflare", {})
    oai = raw_probes.get("openai", {})

    acc_cc = acc.get("region_code") if acc.get("ok") else None
    pol_cc = pol.get("country_code") if pol.get("ok") else None
    play_cc = play.get("country_code") if play.get("ok") else None
    gem_cc = gem.get("country_code") if gem.get("ok") else None
    gem_ok = bool(gem.get("available")) if gem.get("ok") else None
    yt_cc = yt.get("region_code") if yt.get("ok") else None
    yt_cn = bool(yt.get("has_google_cn")) if yt.get("ok") else False
    home_cc = home.get("country_code") if home.get("ok") else None
    home_cn = bool(home.get("has_google_cn")) if home.get("ok") else False
    cf_cc = cf.get("country_code") if cf.get("ok") else None
    oai_ok = bool(oai.get("available")) if oai.get("ok") else None
    seen_ip = yt.get("seen_ip") if yt.get("ok") else None

    reasons: list[str] = []
    info_notes: list[str] = []
    verdict: Verdict

    if not any([acc_cc, pol_cc, gem_cc, yt_cc, play_cc, home_cc, cf_cc]):
        verdict = "ERROR"
        reasons.append("所有核心探针均超时或连接失败")
    elif (
        acc_cc == "CN"
        or pol_cc == "CN"
        or play_cc == "CN"
        or gem_cc == "CN"
        or yt_cc == "CN"
        or home_cc == "CN"
        or yt_cn
        or home_cn
    ):
        verdict = "PARTIAL_CN"
        if acc_cc == "CN":
            reasons.append("登录系统=CN")
        if pol_cc == "CN":
            reasons.append("服务条款=CN")
        if play_cc == "CN":
            reasons.append("应用商店=CN")
        if gem_cc == "CN":
            reasons.append("Gemini=CN")
        if yt_cc == "CN":
            reasons.append("影音=CN")
        if home_cc == "CN":
            reasons.append("搜索首页=CN")
        if yt_cn or home_cn:
            reasons.append("命中 google.cn")
        if oai_ok is False:
            reasons.append("OpenAI受限")
    elif (
        (acc_cc in GEMINI_RESTRICTED_CODES)
        or (pol_cc in GEMINI_RESTRICTED_CODES)
        or (yt_cc in GEMINI_RESTRICTED_CODES)
        or (home_cc in GEMINI_RESTRICTED_CODES)
        or (gem_ok is False)
        or (oai_ok is False)
    ):
        verdict = "RESTRICTED"
        if acc_cc in GEMINI_RESTRICTED_CODES:
            reasons.append(f"登录={acc_cc}")
        if pol_cc in GEMINI_RESTRICTED_CODES:
            reasons.append(f"条款={pol_cc}")
        if yt_cc in GEMINI_RESTRICTED_CODES:
            reasons.append(f"影音={yt_cc}")
        if home_cc in GEMINI_RESTRICTED_CODES:
            reasons.append(f"搜索首页={home_cc}")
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
                if play_cc and play_cc != unique_core[0]:
                    info_notes.append(f"商店参考地区={play_cc}（与核心 {unique_core[0]} 不同）")
                elif not play_cc:
                    info_notes.append("商店地区未解析（非阻塞）")
                if home_cc and home_cc != unique_core[0]:
                    info_notes.append(f"搜索页参考地区={home_cc}（与核心 {unique_core[0]} 不同）")
            else:
                verdict = "SPLIT"
                reasons.append("谷歌多线国家分裂: " + "/".join(unique_core))

    probe_outcomes: dict[str, ProbeOutcome] = {}
    value_map = {
        "accounts": acc_cc,
        "policies": pol_cc,
        "play": play_cc,
        "gemini": gem_cc,
        "youtube_sw": yt_cc,
        "google_home": home_cc,
        "cloudflare": cf_cc,
        "openai": oai_ok,
    }
    for key, raw in raw_probes.items():
        probe_outcomes[key] = ProbeOutcome(
            ok=bool(raw.get("ok")),
            value=value_map.get(key),
            error=raw.get("error"),
            latency_ms=raw.get("latency_ms"),
            raw={k: v for k, v in raw.items() if k != "body"},
        )

    return NodeResult(
        node=node_name,
        delay_ms=delay_ms,
        verdict=verdict,
        verdict_label=VERDICT_META[verdict][0],
        reasons=reasons,
        info_notes=info_notes,
        cf_loc=cf_cc,
        cf_ip=cf.get("ip") if cf.get("ok") else None,
        google_seen_ip=seen_ip,
        accounts=acc_cc,
        policies=pol_cc,
        play=play_cc,
        gemini=gem_cc,
        gemini_available=gem_ok,
        youtube=yt_cc,
        home=home_cc,
        openai_available=oai_ok,
        probes=probe_outcomes,
    )


def sort_nodes(nodes: list[NodeResult]) -> list[NodeResult]:
    return sorted(
        nodes,
        key=lambda x: (
            VERDICT_META.get(x.verdict, ("", 9))[1],
            x.delay_ms if x.delay_ms is not None else 999999,
            x.node,
        ),
    )


def compute_counts(nodes: list[NodeResult]) -> BatchCounts:
    clean = sum(1 for x in nodes if x.verdict == "CLEAN")
    cn = sum(1 for x in nodes if x.verdict == "PARTIAL_CN")
    restricted = sum(1 for x in nodes if x.verdict == "RESTRICTED")
    incomplete = sum(1 for x in nodes if x.verdict == "INCOMPLETE")
    split = sum(1 for x in nodes if x.verdict == "SPLIT")
    err = sum(1 for x in nodes if x.verdict == "ERROR")
    return BatchCounts(
        CLEAN=clean,
        PARTIAL_CN=cn,
        RESTRICTED=restricted,
        INCOMPLETE=incomplete,
        SPLIT=split,
        INCOMPLETE_OR_SPLIT=incomplete + split,
        ERROR=err,
    )


def build_shared_clusters(nodes: list[NodeResult]) -> list[SharedCluster]:
    by_ip: dict[str, list[NodeResult]] = {}
    for x in nodes:
        if x.google_seen_ip:
            by_ip.setdefault(x.google_seen_ip, []).append(x)

    clusters: list[SharedCluster] = []
    for idx, (ip, group) in enumerate(sorted(by_ip.items(), key=lambda kv: (-len(kv[1]), kv[0])), start=1):
        if len(group) < 2:
            continue
        verdicts: dict[str, int] = {}
        for item in group:
            verdicts[item.verdict] = verdicts.get(item.verdict, 0) + 1
        clusters.append(
            SharedCluster(
                cluster_id=f"CL-{idx:02d}",
                google_seen_ip=ip,
                count=len(group),
                verdicts=verdicts,
                nodes=[x.node for x in group],
            )
        )
    return clusters


def compute_clean_whitelist(nodes: list[NodeResult]) -> tuple[list[str], str]:
    clean_names = [x.node for x in nodes if x.verdict == "CLEAN"]
    return clean_names, build_whitelist_regex(clean_names)


def build_single_summary(results: dict[str, dict[str, Any]]) -> SingleProbeSummary:
    """汇总谷歌全系业务线国家判定、影音独立分流、双栈差异、多出口轮换与风险属性。"""
    google_checks: dict[str, str] = {}
    core_checks: dict[str, str] = {}
    mapping = (
        ("google_accounts", "region_code", "谷歌登录系统", True),
        ("policies", "country_code", "服务条款", True),
        ("google_play", "country_code", "谷歌应用商店", True),
        ("google_gemini", "country_code", "谷歌大模型", True),
        ("youtube_sw", "region_code", "影音服务", False),
        ("google_home", "country_code", "谷歌搜索首页", True),
    )
    for key, field, label, is_core in mapping:
        item = results.get(key, {})
        if item.get("ok") and item.get(field):
            code = str(item[field])
            google_checks[label] = code
            if is_core:
                core_checks[label] = code

    unique_codes = sorted(set(google_checks.values()))
    core_codes = sorted(set(core_checks.values()))
    consistent = len(unique_codes) == 1
    login_code = google_checks.get("谷歌登录系统")
    yt_code = google_checks.get("影音服务")

    pub_info = results.get("public_ip", {})
    seen_info = results.get("google_seen_ip", {})
    v4_ip = pub_info.get("ip") if pub_info.get("ok") else None
    google_seen_ip = seen_info.get("ip") if seen_info.get("ok") else None
    cf_ip = results.get("cloudflare", {}).get("ip") if results.get("cloudflare", {}).get("ok") else None

    seen_ips = {ip for ip in (v4_ip, google_seen_ip, cf_ip) if ip}
    dual_exit = bool(v4_ip and google_seen_ip and v4_ip != google_seen_ip)

    # 判定是否属于「谷歌核心线一致、仅 YouTube 影音线走独立代理分流」
    pub_cc = str(pub_info.get("country_code") or "").upper()
    same_v4_split = bool(
        v4_ip and google_seen_ip and v4_ip != google_seen_ip and not _is_ipv6(v4_ip) and not _is_ipv6(google_seen_ip)
    )
    core_matches_pub = bool(len(core_codes) == 1 and pub_cc and core_codes[0] == pub_cc)
    youtube_split_only = bool(
        len(core_codes) == 1
        and core_codes[0] != "CN"
        and yt_code is not None
        and yt_code != core_codes[0]
        and (same_v4_split or core_matches_pub)
    )

    # 负载均衡池仅比对常规出口与 Cloudflare 边缘出口（避免将 YouTube 独立分流出口误判为负载均衡池）
    v4_vs_cf_diff = bool(v4_ip and cf_ip and v4_ip != cf_ip and _same_ip_family(v4_ip, cf_ip))
    seen_vs_cf_diff = bool(
        not v4_ip and google_seen_ip and cf_ip and google_seen_ip != cf_ip and _same_ip_family(google_seen_ip, cf_ip)
    )
    rotating_pool = v4_vs_cf_diff or seen_vs_cf_diff

    warnings: list[str] = []
    info_notes: list[str] = []

    if login_code == "CN":
        warnings.append("谷歌账号登录系统已将当前出口判定为 CN（中国），登录验证极易触发国内位置或异地风控。")
    gem = results.get("google_gemini", {})
    if gem.get("ok") and not gem.get("available"):
        warnings.append(
            f"谷歌大模型当前判定为 {gem.get('country_code') or gem.get('region_code3')}，属于受限地区（不可用）。"
        )

    if youtube_split_only:
        yt_ip_note = f"，出口 {google_seen_ip}" if google_seen_ip else ""
        info_notes.append(
            f"检测到 YouTube 影音线独立分流（影音归属 {yt_code}{yt_ip_note}），"
            f"谷歌核心业务（{' / '.join(core_checks.keys())}）与常规出口一致均为 {core_codes[0]}，未影响核心纯净度。"
        )
    else:
        if not consistent and len(unique_codes) > 1:
            detail = "、".join(f"{k}={v}" for k, v in google_checks.items())
            warnings.append(f"谷歌内部业务线判定分裂（{detail}），典型表现为局部送中、代理规则分流或多出口轮换。")
        if dual_exit:
            if _is_ipv6(google_seen_ip):
                warnings.append(
                    f"谷歌影音线回显出口（{google_seen_ip}，IPv6）与常规参考出口（{v4_ip}）不同，"
                    "存在 IPv4 / IPv6 双栈差异，排查送中请重点核查 IPv6 出口归属。"
                )
            else:
                warnings.append(
                    f"谷歌影音线回显出口（{google_seen_ip}，另一条 IPv4）与常规参考出口（{v4_ip}）不同，"
                    "可能存在代理规则分流或多出口转发。"
                )

    if rotating_pool:
        ref_pool_ip = v4_ip if v4_vs_cf_diff else google_seen_ip
        warnings.append(f"检测到同协议多出口负载均衡池（参考 {ref_pool_ip} vs 边缘 {cf_ip}），不同请求可能落到不同出口导致地区抖动。")

    # 影音独立分流时，出口属性（宽带/机房/代理）应以核心常规出口为准，而非影音分流节点
    if youtube_split_only and pub_info.get("ok"):
        ref_geo = pub_info
    else:
        ref_geo = seen_info if seen_info.get("ok") else pub_info
    if ref_geo.get("ok") and (ref_geo.get("is_hosting") or ref_geo.get("is_proxy")):
        flags = []
        if ref_geo.get("is_hosting"):
            flags.append("机房托管段")
        if ref_geo.get("is_proxy"):
            flags.append("已知代理出口")
        warnings.append(f"出口属性标记为【{' + '.join(flags)}】，谷歌搜索底栏可能降级为仅显示国家，且风控敏感度高于住宅宽带。")

    gs = results.get("google_search", {})
    if gs.get("ok") and gs.get("captcha"):
        warnings.append("当前出口在谷歌搜索已触发人机验证（/sorry/ 或 429），说明该出口纯净度偏低。")

    return SingleProbeSummary(
        per_service_codes=google_checks,
        core_codes=core_codes,
        unique_codes=unique_codes,
        consistent=consistent,
        youtube_split_only=youtube_split_only,
        dual_exit=dual_exit,
        rotating_pool=rotating_pool,
        distinct_ips=sorted(seen_ips),
        warnings=warnings,
        info_notes=info_notes,
    )
