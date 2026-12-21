"""确定性脱敏掩码器：保护真实出口 IP、运营商与机场节点前缀，同时保留共享出口簇映射关系。"""

from __future__ import annotations

import ipaddress
import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from .models import BatchReport, NodeResult, SharedCluster, SingleProbeReport

REGION_KEEP_RE = re.compile(
    r"(美国|日本|新加坡|香港|台湾|韩国|英国|德国|法国|荷兰|加拿大|澳大利亚|澳洲|印度|马来西亚|泰国|越南|菲律宾|印尼|土耳其|瑞士|瑞典|芬兰|波兰|意大利|西班牙|巴西|阿根廷|墨西哥|阿联酋|迪拜|俄罗斯|US|USA|JP|SG|HK|TW|KR|UK|GB|DE|FR|NL|CA|AU|IN|MY|TH|VN|PH|ID|TR|CH|SE|FI|PL|IT|ES|BR|AR|MX|AE|RU|洛杉矶|圣何塞|硅谷|西雅图|纽约|东京|大阪|首尔|狮城|台北|伦敦|法兰克福|家宽|住宅|ISP|原生|IPLC|IEPL|倍率|\d+x)",
    re.IGNORECASE,
)

_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_IPV6_RE = re.compile(r"(?<![0-9a-fA-F:])[0-9a-fA-F]{0,4}(?::[0-9a-fA-F]{0,4}){2,7}(?![0-9a-fA-F:])")
_URL_SECRET_QUERY_RE = re.compile(r"([?&](?:key|api_key|token|auth|password|secret)=)[^&\s'\"]+", re.IGNORECASE)
_URL_USERINFO_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^/@\s'\"]+)@")


def redact_proxy_credentials(proxy_url: str | None) -> str | None:
    """移除代理 URL 中的账号密码认证段，避免落盘到历史库或前端展示。"""
    if not proxy_url:
        return proxy_url
    raw = proxy_url.strip()
    try:
        parsed = urlsplit(raw)
        if parsed.username is not None or parsed.password is not None:
            host = parsed.hostname or ""
            if ":" in host and not host.startswith("["):
                host = f"[{host}]"
            netloc = f"***@{host}" + (f":{parsed.port}" if parsed.port is not None else "")
            return urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment))
    except Exception:
        pass
    return _URL_USERINFO_RE.sub(r"\1***@", raw)


def redact_url_secrets(text: str | None, *, extra_secrets: list[str] | None = None) -> str | None:
    """清洗日志或报错文本中的 URL 密钥参数、代理账密与指定敏感明文。"""
    if not text:
        return text
    out = _URL_USERINFO_RE.sub(r"\1***@", text)
    out = _URL_SECRET_QUERY_RE.sub(r"\1***", out)
    for sec in extra_secrets or []:
        if sec and len(sec) >= 4:
            out = out.replace(sec, "***")
    return out


class DeterministicMasker:
    """在同一导出会话内，把相同的 IP / 节点名稳定映射到同一脱敏编号。"""

    def __init__(self, extra_keywords: list[str] | None = None) -> None:
        self._ip_map: dict[str, str] = {}
        self._node_map: dict[str, str] = {}
        self._extra_keywords = [k.strip() for k in (extra_keywords or []) if k and k.strip()]

    def mask_ip(self, ip_val: str | None) -> str | None:
        if not ip_val:
            return ip_val
        key = ip_val.strip()
        if key in self._ip_map:
            return self._ip_map[key]
        idx = len(self._ip_map) + 1
        try:
            addr = ipaddress.ip_address(key)
            if isinstance(addr, ipaddress.IPv4Address):
                parts = key.split(".")
                masked = f"{parts[0]}.{parts[1]}.*.*#{idx:02d}"
            else:
                hextets = addr.exploded.split(":")
                masked = f"{hextets[0]}:{hextets[1]}::#{idx:02d}"
        except ValueError:
            masked = f"IP-MASK#{idx:02d}"
        self._ip_map[key] = masked
        return masked

    def mask_node_name(self, name: str) -> str:
        if not name:
            return name
        if name in self._node_map:
            return self._node_map[name]
        idx = len(self._node_map) + 1
        tags = []
        for m in REGION_KEEP_RE.finditer(name):
            tok = m.group(0)
            if tok.lower() not in {t.lower() for t in tags}:
                tags.append(tok)
            if len(tags) >= 3:
                break
        label = " ".join(tags) if tags else "节点"
        masked = f"[已脱敏] {label}-{idx:02d}"
        self._node_map[name] = masked
        return masked

    def mask_text(self, text: str | None) -> str | None:
        if not text:
            return text
        out = redact_url_secrets(text) or text
        for kw in self._extra_keywords:
            out = re.sub(re.escape(kw), "***", out, flags=re.IGNORECASE)
        out = _IPV4_RE.sub(lambda m: self.mask_ip(m.group(0)) or "***", out)

        def _mask_v6_match(match: re.Match[str]) -> str:
            cand = match.group(0)
            try:
                ipaddress.IPv6Address(cand)
            except ValueError:
                return cand
            return self.mask_ip(cand) or "***"

        out = _IPV6_RE.sub(_mask_v6_match, out)
        return out

    def mask_batch_report(self, report: BatchReport) -> BatchReport:
        masked_nodes: list[NodeResult] = []
        for n in report.nodes:
            m_name = self.mask_node_name(n.node)
            m_probes = {}
            for k, p in n.probes.items():
                raw_copy = _mask_nested(p.raw, self)
                m_probes[k] = p.model_copy(
                    update={
                        "error": self.mask_text(p.error),
                        "raw": raw_copy,
                    }
                )
            masked_nodes.append(
                n.model_copy(
                    update={
                        "node": m_name,
                        "cf_ip": self.mask_ip(n.cf_ip),
                        "google_seen_ip": self.mask_ip(n.google_seen_ip),
                        "reasons": [self.mask_text(r) or "" for r in n.reasons],
                        "info_notes": [self.mask_text(r) or "" for r in n.info_notes],
                        "probes": m_probes,
                    }
                )
            )

        masked_clusters = [
            SharedCluster(
                cluster_id=c.cluster_id,
                google_seen_ip=self.mask_ip(c.google_seen_ip) or c.cluster_id,
                count=c.count,
                verdicts=dict(c.verdicts),
                nodes=[self.mask_node_name(nm) for nm in c.nodes],
            )
            for c in report.shared_google_exit_clusters
        ]

        masked_clean = [self.mask_node_name(nm) for nm in report.clean_node_names]
        masked_regex = "|".join(re.escape(nm) for nm in masked_clean) if masked_clean else ""

        return report.model_copy(
            update={
                "profile_name": "masked-profile.yaml",
                "profile_path": None,
                "include_regex": "***" if report.include_regex else "",
                "exclude_regex": "***" if report.exclude_regex else "",
                "clean_node_names": masked_clean,
                "verified_whitelist_regex": masked_regex,
                "shared_google_exit_clusters": masked_clusters,
                "nodes": masked_nodes,
            }
        )

    def mask_single_report(self, report: SingleProbeReport) -> SingleProbeReport:
        masked_results = _mask_nested(report.results, self)
        masked_m1 = _mask_nested(report.method1_appengine, self) if report.method1_appengine else None
        masked_m2 = _mask_nested(report.method2_maps_geolocation, self) if report.method2_maps_geolocation else None
        masked_summary = report.summary.model_copy(
            update={
                "distinct_ips": [self.mask_ip(ip) or ip for ip in report.summary.distinct_ips],
                "warnings": [self.mask_text(w) or "" for w in report.summary.warnings],
                "info_notes": [self.mask_text(n) or "" for n in report.summary.info_notes],
            }
        )
        masked_changes = [
            c.model_copy(
                update={
                    "old": self.mask_text(c.old),
                    "new": self.mask_text(c.new),
                }
            )
            for c in report.state_diff.changes
        ]
        return report.model_copy(
            update={
                "target_label": self.mask_node_name(report.target_label) if report.proxy_used else "当前出口(已脱敏)",
                "proxy_used": "***" if report.proxy_used else None,
                "results": masked_results,
                "method1_appengine": masked_m1,
                "method2_maps_geolocation": masked_m2,
                "summary": masked_summary,
                "state_diff": report.state_diff.model_copy(update={"changes": masked_changes}),
            }
        )


def _mask_nested(obj: Any, masker: DeterministicMasker) -> Any:
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in ("ip", "seen_ip", "google_seen_ip", "cf_ip", "query") and isinstance(v, str):
                out[k] = masker.mask_ip(v)
            elif k in ("lat", "lng") and isinstance(v, (int, float)):
                out[k] = round(v, 1)
            elif k in ("lat_long",) and isinstance(v, str):
                out[k] = "已脱敏坐标"
            elif k in ("maps_url",) and isinstance(v, str):
                out[k] = "https://www.google.com/maps"
            elif k in ("asn", "isp", "org") and isinstance(v, str):
                out[k] = "[已脱敏运营商]"
            else:
                out[k] = _mask_nested(v, masker)
        return out
    if isinstance(obj, list):
        return [_mask_nested(item, masker) for item in obj]
    if isinstance(obj, str):
        return masker.mask_text(obj)
    return obj
