"""Clash / Mihomo 全节点并发批量检测引擎（零第三方依赖，纯标准库）。

原理：
  在系统临时目录启动单个隔离 verge-mihomo / mihomo 沙盒进程，通过 listeners[].proxy
  为每个工作线程分配独立本地回环端口与独立 select 分组（WORKER_0..WORKER_k），
  全程零干扰运行中的桌面代理，支持默认 8 路真并发快速审计订阅内全部真实节点：
    - 谷歌登录系统 (accounts.google.com)
    - 谷歌服务条款 (policies.google.com/terms)
    - 谷歌大模型 (gemini.google.com)
    - 影音服务地区与 google.cn 标记 (youtube.com/sw.js_data)
    - 谷歌应用商店与搜索首页 (play.google.com / google.com)
    - Cloudflare 边缘出口 (cdn-cgi/trace)
    - OpenAI 地区门禁 (ios.chat.openai.com)

用法示例：
    python batch_clash_check.py
    python batch_clash_check.py --workers 8 --timeout 9
    python batch_clash_check.py --include "美国|新加坡|日本" --exclude "免费|下载专用"
    python batch_clash_check.py --profile "C:\\path\\to\\sub.yaml"
    python batch_clash_check.py --no-export
"""

import argparse
import concurrent.futures
import datetime
import json
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request

from method3_no_key_probe import probe_node_compact

INFO_NODE_PATTERN = re.compile(
    r"剩余|流量|到期|重置|官网|建议|套餐|过期|有效|网址|客服|通知|群组|频道|订阅|更新|Traffic|Expire|Reset|Website|Notice|Status",
    re.I,
)

VERDICT_META = {
    "CLEAN": ("全线真纯净", 0),
    "INCOMPLETE": ("偶发超时(无送中)", 1),
    "SPLIT": ("多线分裂", 2),
    "PARTIAL_CN": ("已送中(CN)", 3),
    "RESTRICTED": ("地区/AI受限", 4),
    "ERROR": ("不可用/全超时", 5),
}


def find_clash_verge_dir() -> str | None:
    candidates = []
    if os.name == "nt":
        appdata = os.environ.get("APPDATA", "")
        if appdata:
            candidates.append(os.path.join(appdata, "io.github.clash-verge-rev.clash-verge-rev"))
            candidates.append(os.path.join(appdata, "clash-verge"))
    else:
        home = os.path.expanduser("~")
        candidates.extend(
            [
                os.path.join(home, "Library", "Application Support", "io.github.clash-verge-rev.clash-verge-rev"),
                os.path.join(home, ".config", "io.github.clash-verge-rev.clash-verge-rev"),
            ]
        )
    for d in candidates:
        if d and os.path.isdir(d):
            return d
    return None


def find_active_profile(clash_dir: str) -> tuple[str | None, str | None]:
    """零依赖解析 profiles.yaml，仅提取 current 对应的文件名与展示名（不读取任何 URL/Token）。"""
    profiles_yaml = os.path.join(clash_dir, "profiles.yaml")
    if not os.path.isfile(profiles_yaml):
        return None, None

    with open(profiles_yaml, "r", encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()

    current_uid = None
    for line in lines:
        m = re.match(r"^current:\s*['\"]?([^'\"\s#]+)", line)
        if m:
            current_uid = m.group(1).strip()
            break

    if not current_uid:
        return None, None

    in_target = False
    file_name = None
    display_name = None
    for line in lines:
        m_uid = re.match(r"^-\s+uid:\s*['\"]?([^'\"\s#]+)", line)
        if m_uid:
            if in_target:
                break
            in_target = m_uid.group(1).strip() == current_uid
            continue
        if in_target:
            m_file = re.match(r"^\s+file:\s*['\"]?([^'\"\r\n#]+)", line)
            if m_file:
                file_name = m_file.group(1).strip()
            m_name = re.match(r"^\s+name:\s*['\"]?([^'\"\r\n#]+)", line)
            if m_name and m_name.group(1).strip().lower() != "null":
                display_name = m_name.group(1).strip()

    if not file_name:
        return None, None

    full_path = os.path.join(clash_dir, "profiles", file_name)
    if os.path.isfile(full_path):
        return full_path, display_name or file_name
    return None, None


def find_mihomo_binary() -> str | None:
    env_bin = os.environ.get("MIHOMO_BIN", "").strip()
    if env_bin and os.path.isfile(env_bin):
        return env_bin

    candidates = []
    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "")
        candidates.extend(
            [
                r"D:\Clash Verge\verge-mihomo.exe",
                r"C:\Program Files\Clash Verge\verge-mihomo.exe",
                r"D:\Program Files\Clash Verge\verge-mihomo.exe",
                os.path.join(local_app, "Programs", "Clash Verge", "verge-mihomo.exe"),
                r"C:\Program Files\Mihomo Party\resources\sidecar\mihomo.exe",
            ]
        )
    else:
        candidates.extend(
            [
                "/Applications/Clash Verge.app/Contents/MacOS/verge-mihomo",
                "/Applications/Clash Verge.app/Contents/MacOS/mihomo",
                "/Applications/Mihomo Party.app/Contents/Resources/sidecar/mihomo",
                "/opt/homebrew/bin/mihomo",
                "/usr/local/bin/mihomo",
            ]
        )

    for path in candidates:
        if path and os.path.isfile(path):
            return path

    return shutil.which("verge-mihomo") or shutil.which("mihomo")


def pick_free_ports(count: int) -> list[int]:
    socks = []
    ports = []
    try:
        for _ in range(count):
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.bind(("127.0.0.1", 0))
            ports.append(s.getsockname()[1])
            socks.append(s)
    finally:
        for s in socks:
            try:
                s.close()
            except Exception:
                pass
    return ports


def re2_escape(text: str) -> str:
    return re.sub(r"([.\\+*?()|\[\]{}^$])", r"\\\1", text)


def run_batch_clash_check(
    profile_path: str | None = None,
    mihomo_bin: str | None = None,
    data_dir: str | None = None,
    workers: int = 8,
    timeout: int = 9,
    include_regex: str = "",
    exclude_regex: str = "",
    ip_version: str = "ipv4",
    retry_incomplete: bool = True,
    quiet: bool = False,
) -> dict:
    clash_dir = data_dir or find_clash_verge_dir()
    profile_name = None
    if not profile_path:
        if not clash_dir:
            raise RuntimeError("未自动发现 Clash Verge 配置目录，请通过 --profile 手动指定订阅 YAML 文件。")
        profile_path, profile_name = find_active_profile(clash_dir)
        if not profile_path:
            raise RuntimeError(f"未能从 {clash_dir}\\profiles.yaml 解析出当前激活订阅，请通过 --profile 指定。")
    else:
        profile_path = os.path.abspath(profile_path)
        profile_name = os.path.basename(profile_path)

    if not os.path.isfile(profile_path):
        raise FileNotFoundError(f"订阅文件不存在: {profile_path}")

    mihomo = mihomo_bin or find_mihomo_binary()
    if not mihomo or not os.path.isfile(mihomo):
        raise RuntimeError("未找到 verge-mihomo / mihomo 可执行文件，请通过 --mihomo-bin 或环境变量 MIHOMO_BIN 指定。")

    workers = max(1, min(int(workers), 16))
    ports = pick_free_ports(workers + 1)
    ctrl_port = ports[0]
    worker_ports = ports[1:]

    iso_dir = tempfile.mkdtemp(prefix="google_ip_batch_")
    local_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    proc = None
    t_start = time.time()

    try:
        if clash_dir and os.path.isdir(clash_dir):
            for fn in ("geoip.dat", "geosite.dat", "Country.mmdb", "country.mmdb"):
                src = os.path.join(clash_dir, fn)
                if os.path.isfile(src):
                    shutil.copy2(src, os.path.join(iso_dir, fn))

        abs_profile = os.path.abspath(profile_path).replace("\\", "/")
        ip_ver_yaml = f'\n      ip-version: "{ip_version}"' if ip_version and ip_version != "dual" else ""
        sandbox_ipv6 = "false" if ip_version == "ipv4" else "true"

        listeners_lines = []
        groups_lines = []
        for idx, port in enumerate(worker_ports):
            wname = f"WORKER_{idx}"
            listeners_lines.append(
                f"  - name: l_{idx}\n"
                f"    type: mixed\n"
                f"    port: {port}\n"
                f"    listen: 127.0.0.1\n"
                f"    proxy: {wname}"
            )
            groups_lines.append(
                f"  - name: {wname}\n"
                f"    type: select\n"
                f"    use: [Sub1]"
            )

        cfg_text = f"""mode: rule
log-level: silent
ipv6: {sandbox_ipv6}
external-controller: 127.0.0.1:{ctrl_port}
dns:
  enable: true
  ipv6: {sandbox_ipv6}
  default-nameserver: [223.5.5.5, 119.29.29.29]
  nameserver: [https://223.5.5.5/dns-query, https://1.12.12.12/dns-query]
proxy-providers:
  Sub1:
    type: file
    path: "{abs_profile}"
    override:{ip_ver_yaml if ip_ver_yaml else " {}"}
listeners:
{chr(10).join(listeners_lines)}
proxy-groups:
{chr(10).join(groups_lines)}
rules:
  - MATCH,DIRECT
"""
        cfg_file = os.path.join(iso_dir, "sandbox.yaml")
        with open(cfg_file, "w", encoding="utf-8") as f:
            f.write(cfg_text)

        safe_dirs = list(
            dict.fromkeys(
                [p for p in (clash_dir, os.path.dirname(os.path.abspath(profile_path)), iso_dir) if p]
            )
        )
        env = os.environ.copy()
        existing_safe = env.get("SAFE_PATHS", "")
        env["SAFE_PATHS"] = os.pathsep.join([d for d in ([existing_safe] + safe_dirs) if d])

        proc = subprocess.Popen(
            [mihomo, "-d", iso_dir, "-f", cfg_file],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=env,
        )

        ready = False
        for _ in range(40):
            time.sleep(0.2)
            try:
                with local_opener.open(f"http://127.0.0.1:{ctrl_port}/version", timeout=1):
                    ready = True
                    break
            except Exception:
                pass
        if not ready:
            raise RuntimeError("隔离 Mihomo 沙盒启动超时，请检查内核版本（需 Mihomo v1.18+）与订阅文件格式。")

        with local_opener.open(f"http://127.0.0.1:{ctrl_port}/proxies/WORKER_0", timeout=3) as r:
            all_raw_nodes = json.loads(r.read().decode("utf-8")).get("all", [])

        inc_re = re.compile(include_regex, re.I) if include_regex else None
        exc_re = re.compile(exclude_regex, re.I) if exclude_regex else None

        nodes = []
        skipped_info = 0
        for n in all_raw_nodes:
            if INFO_NODE_PATTERN.search(n):
                skipped_info += 1
                continue
            if inc_re and not inc_re.search(n):
                continue
            if exc_re and exc_re.search(n):
                continue
            nodes.append(n)

        if not quiet:
            print(
                f"已加载订阅: {profile_name} | 真实节点: {len(nodes)} 个（已自动跳过伪信息节点 {skipped_info} 个）| 并发沙盒端口: {workers} 路",
                flush=True,
            )

        # 一步并发获取全节点 204 基础延迟（约 2~3 秒）
        delay_map = {}
        try:
            q_url = urllib.parse.quote("https://cp.cloudflare.com/generate_204", safe="")
            with local_opener.open(
                f"http://127.0.0.1:{ctrl_port}/group/WORKER_0/delay?url={q_url}&timeout=4000&expected=204",
                timeout=10,
            ) as r:
                delay_map = json.loads(r.read().decode("utf-8"))
        except Exception:
            delay_map = {}

        task_queue: queue.Queue[tuple[int, str]] = queue.Queue()
        for idx, n in enumerate(nodes):
            task_queue.put((idx, n))

        results_by_idx: dict[int, dict] = {}
        progress_lock = threading.Lock()
        done_count = 0
        total_count = len(nodes)

        def worker_loop(worker_idx: int):
            nonlocal done_count
            group_name = f"WORKER_{worker_idx}"
            proxy_url = f"http://127.0.0.1:{worker_ports[worker_idx]}"
            while True:
                try:
                    idx, node_name = task_queue.get_nowait()
                except queue.Empty:
                    return

                try:
                    local_opener.open(
                        urllib.request.Request(
                            f"http://127.0.0.1:{ctrl_port}/proxies/{group_name}",
                            data=json.dumps({"name": node_name}).encode("utf-8"),
                            headers={"Content-Type": "application/json"},
                            method="PUT",
                        ),
                        timeout=3,
                    )
                    probe_res = probe_node_compact(proxy_url, timeout=timeout)
                    if retry_incomplete and probe_res.get("verdict") == "INCOMPLETE":
                        probe_res = probe_node_compact(proxy_url, timeout=min(timeout + 3, 15))
                except Exception as exc:
                    probe_res = {
                        "verdict": "ERROR",
                        "reasons": [f"沙盒切换或探测异常: {exc}"],
                        "cf_loc": None,
                        "cf_ip": None,
                        "google_seen_ip": None,
                        "accounts": None,
                        "policies": None,
                        "play": None,
                        "gemini": None,
                        "gemini_available": None,
                        "youtube": None,
                        "home": None,
                        "openai_available": None,
                    }

                entry = {
                    "node": node_name,
                    "delay_ms": delay_map.get(node_name),
                    "verdict": probe_res["verdict"],
                    "verdict_label": VERDICT_META.get(probe_res["verdict"], (probe_res["verdict"], 9))[0],
                    "reasons": probe_res["reasons"],
                    "cf_loc": probe_res["cf_loc"],
                    "cf_ip": probe_res["cf_ip"],
                    "google_seen_ip": probe_res["google_seen_ip"],
                    "accounts": probe_res["accounts"],
                    "policies": probe_res["policies"],
                    "play": probe_res["play"],
                    "gemini": probe_res["gemini"],
                    "gemini_available": probe_res["gemini_available"],
                    "youtube": probe_res["youtube"],
                    "home": probe_res["home"],
                    "openai_available": probe_res["openai_available"],
                }

                with progress_lock:
                    results_by_idx[idx] = entry
                    done_count += 1
                    if not quiet:
                        d_str = f"{entry['delay_ms']}ms" if entry["delay_ms"] is not None else "超时"
                        print(
                            f"  [{done_count:02d}/{total_count:02d}] {node_name} ({d_str}) -> "
                            f"{entry['verdict_label']} | 登录={entry['accounts'] or '-'} 条款={entry['policies'] or '-'} "
                            f"Gemini={entry['gemini'] or '-'} YT={entry['youtube'] or '-'} OpenAI={'OK' if entry['openai_available'] else ('NO' if entry['openai_available'] is False else '-')}",
                            flush=True,
                        )
                task_queue.task_done()

        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(worker_loop, i) for i in range(workers)]
            for f in futs:
                f.result()

    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except Exception:
                proc.kill()
        shutil.rmtree(iso_dir, ignore_errors=True)

    elapsed_sec = round(time.time() - t_start, 1)
    ordered_nodes = [results_by_idx[i] for i in sorted(results_by_idx.keys())]
    sorted_nodes = sorted(
        ordered_nodes,
        key=lambda x: (
            VERDICT_META.get(x["verdict"], ("", 9))[1],
            x["delay_ms"] if x["delay_ms"] is not None else 999999,
        ),
    )

    clean_nodes = [x for x in sorted_nodes if x["verdict"] == "CLEAN"]
    partial_cn_nodes = [x for x in sorted_nodes if x["verdict"] == "PARTIAL_CN"]
    restricted_nodes = [x for x in sorted_nodes if x["verdict"] == "RESTRICTED"]
    incomplete_nodes = [x for x in sorted_nodes if x["verdict"] in ("INCOMPLETE", "SPLIT")]
    error_nodes = [x for x in sorted_nodes if x["verdict"] == "ERROR"]

    # 识别共享谷歌出口池（方便一眼发现机场按区域集中送中）
    shared_google_ips: dict[str, list[str]] = {}
    for x in sorted_nodes:
        gip = x.get("google_seen_ip")
        if gip:
            shared_google_ips.setdefault(gip, []).append(x["node"])
    shared_clusters = [
        {"google_seen_ip": ip, "count": len(ns), "nodes": ns}
        for ip, ns in sorted(shared_google_ips.items(), key=lambda kv: -len(kv[1]))
        if len(ns) >= 2
    ]

    clean_names = [x["node"] for x in clean_nodes]
    whitelist_regex = "|".join(re2_escape(n) for n in clean_names) if clean_names else ""

    return {
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "profile_name": profile_name,
        "elapsed_seconds": elapsed_sec,
        "total_tested": len(sorted_nodes),
        "counts": {
            "CLEAN": len(clean_nodes),
            "PARTIAL_CN": len(partial_cn_nodes),
            "RESTRICTED": len(restricted_nodes),
            "INCOMPLETE_OR_SPLIT": len(incomplete_nodes),
            "ERROR": len(error_nodes),
        },
        "clean_node_names": clean_names,
        "verified_whitelist_regex": whitelist_regex,
        "shared_google_exit_clusters": shared_clusters,
        "nodes": sorted_nodes,
    }


def _md_cell(text: str) -> str:
    return str(text).replace("|", "\\|")


def render_markdown_report(report: dict) -> str:
    c = report["counts"]
    lines = [
        f"# Clash 全节点谷歌与 OpenAI 纯净度批量体检报告",
        "",
        f"- **检测时间**：{report['generated_at']}",
        f"- **订阅名称**：`{report['profile_name']}`",
        f"- **测试节点总数**：{report['total_tested']} 个（耗时 {report['elapsed_seconds']} 秒）",
        f"- **分类汇总**：全线真纯净 **{c['CLEAN']}** 个｜局部/全线送中 **{c['PARTIAL_CN']}** 个｜地区或 AI 受限 **{c['RESTRICTED']}** 个｜偶发超时或分裂 **{c['INCOMPLETE_OR_SPLIT']}** 个｜不可用 **{c['ERROR']}** 个",
        "",
        "## 一、全线真纯净节点（可直接放进 `💎 纯净节点`）",
        "",
    ]
    clean_rows = [x for x in report["nodes"] if x["verdict"] == "CLEAN"]
    if clean_rows:
        lines.append("| 节点名称 | 204 延迟 | CF 出口 | 登录系统 | 服务条款 | Gemini | 影音 | OpenAI | 谷歌所见出口 |")
        lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |")
        for x in clean_rows:
            d = f"{x['delay_ms']}ms" if x["delay_ms"] is not None else "-"
            lines.append(
                f"| `{_md_cell(x['node'])}` | `{d}` | `{x['cf_loc'] or '-'}` | `{x['accounts'] or '-'}` | `{x['policies'] or '-'}` | "
                f"`{x['gemini'] or '-'}` | `{x['youtube'] or '-'}` | `OK` | `{x['google_seen_ip'] or '-'}` |"
            )
        lines.extend(
            [
                "",
                "### 可直接复用的白名单正则（`Script.js`）",
                "",
                "```text",
                report["verified_whitelist_regex"],
                "```",
            ]
        )
    else:
        lines.append("本次未检测到全线一致且 OpenAI 可用的真纯净节点。")

    if report["shared_google_exit_clusters"]:
        lines.extend(["", "## 二、共享谷歌出口聚合检测（识别机场后端共享落地）", ""])
        for cl in report["shared_google_exit_clusters"]:
            sample = "、".join(f"`{n}`" for n in cl["nodes"][:6])
            more = f" 等共 {cl['count']} 个节点" if cl["count"] > 6 else f"（共 {cl['count']} 个节点）"
            lines.append(f"- 共享出口 `{cl['google_seen_ip']}`：{sample}{more}")

    lines.extend(
        [
            "",
            "## 三、全量节点明细表",
            "",
            "| 评级 | 节点名称 | 204 延迟 | CF | 登录 | 条款 | Gemini | 影音 | OpenAI | 诊断说明 |",
            "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
        ]
    )
    for x in report["nodes"]:
        d = f"{x['delay_ms']}ms" if x["delay_ms"] is not None else "超时"
        oai = "OK" if x["openai_available"] else ("NO" if x["openai_available"] is False else "-")
        reason = "；".join(x["reasons"])
        lines.append(
            f"| {x['verdict_label']} | `{_md_cell(x['node'])}` | `{d}` | `{x['cf_loc'] or '-'}` | `{x['accounts'] or '-'}` | "
            f"`{x['policies'] or '-'}` | `{x['gemini'] or '-'}` | `{x['youtube'] or '-'}` | `{oai}` | {_md_cell(reason)} |"
        )
    lines.append("")
    return "\n".join(lines)


def save_reports(report: dict, output_dir: str) -> tuple[str, str]:
    os.makedirs(output_dir, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    md_text = render_markdown_report(report)
    json_text = json.dumps(report, ensure_ascii=False, indent=2)

    ts_md = os.path.join(output_dir, f"clash_batch_{ts}.md")
    ts_json = os.path.join(output_dir, f"clash_batch_{ts}.json")
    latest_md = os.path.join(output_dir, "latest_clash_report.md")
    latest_json = os.path.join(output_dir, "latest_clash_report.json")

    for path, content in ((ts_md, md_text), (latest_md, md_text), (ts_json, json_text), (latest_json, json_text)):
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
    return ts_md, ts_json


def print_summary(report: dict, saved_paths: tuple[str, str] | None = None) -> None:
    c = report["counts"]
    print("\n" + "=" * 78)
    print(f"【Clash 全节点批量体检汇总】订阅: {report['profile_name']} | 总耗时: {report['elapsed_seconds']}s")
    print("=" * 78)
    print(
        f"总计 {report['total_tested']} 个节点 -> "
        f"全线真纯净: {c['CLEAN']} | 已送中(CN): {c['PARTIAL_CN']} | 地区/AI受限: {c['RESTRICTED']} | "
        f"偶发超时/分裂: {c['INCOMPLETE_OR_SPLIT']} | 不可用: {c['ERROR']}"
    )

    clean_rows = [x for x in report["nodes"] if x["verdict"] == "CLEAN"]
    print("\n[1. 全线真纯净节点（谷歌登录/条款/大模型/影音全一致 + OpenAI 可用）]")
    if clean_rows:
        for x in clean_rows:
            d = f"{x['delay_ms']}ms" if x["delay_ms"] is not None else "-"
            print(
                f"  * {x['node']}  ({d}) | 归属={x['accounts']} | 谷歌出口={x['google_seen_ip'] or '-'}"
            )
        print("\n可直接复制的白名单正则：")
        print(f"  {report['verified_whitelist_regex']}")
    else:
        print("  （无）")

    cn_rows = [x for x in report["nodes"] if x["verdict"] == "PARTIAL_CN"]
    if cn_rows:
        print(f"\n[2. 已送中节点（共 {len(cn_rows)} 个，切勿放进谷歌/AI纯净组）]")
        for x in cn_rows:
            print(
                f"  - {x['node']} | 登录={x['accounts'] or '-'} 条款={x['policies'] or '-'} "
                f"Gemini={x['gemini'] or '-'} YT={x['youtube'] or '-'} ({'；'.join(x['reasons'])})"
            )

    other_rows = [x for x in report["nodes"] if x["verdict"] not in ("CLEAN", "PARTIAL_CN")]
    if other_rows:
        print(f"\n[3. 其他节点：受限 / 偶发超时 / 不可用（共 {len(other_rows)} 个）]")
        for x in other_rows:
            print(f"  - {x['node']} [{x['verdict_label']}] ({'；'.join(x['reasons'])})")

    if saved_paths:
        print("\n" + "-" * 78)
        print(f"已自动导出可读报告 : {saved_paths[0]}")
        print(f"已自动导出结构数据 : {saved_paths[1]}")
        print(f"最新固定路径       : {os.path.join(os.path.dirname(saved_paths[0]), 'latest_clash_report.md')}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="隔离沙盒并发批量检测 Clash 代理全部节点的谷歌与 OpenAI 纯净度")
    parser.add_argument("--profile", default=None, help="可选：指定 Clash 订阅 YAML 路径（不填则自动读取当前激活订阅）")
    parser.add_argument("--mihomo-bin", default=None, help="可选：指定 verge-mihomo / mihomo 可执行文件路径")
    parser.add_argument("--data-dir", default=None, help="可选：指定 Clash Verge 配置目录")
    parser.add_argument("--workers", type=int, default=8, help="并发检测工作端口数（默认 8，上限 16）")
    parser.add_argument("--timeout", type=int, default=9, help="单节点单项探针限时秒数（默认 9）")
    parser.add_argument("--include", default="", help="可选：仅测试名称匹配该正则的节点，例如 '美国|日本|新加坡'")
    parser.add_argument("--exclude", default="", help="可选：跳过名称匹配该正则的节点，例如 '免费|下载专用'")
    parser.add_argument(
        "--ip-version",
        choices=["ipv4", "dual", "ipv6", "ipv4-prefer", "ipv6-prefer"],
        default="ipv4",
        help="本机连代理服务器的协议版本（默认 ipv4，避免无公网 IPv6 卡顿）",
    )
    parser.add_argument("--no-export", action="store_true", help="仅在终端输出，不自动导出 reports/ 下的报告文件")
    parser.add_argument("--output-dir", default=None, help="自定义报告导出目录（默认项目下 reports/）")
    parser.add_argument("--json", action="store_true", dest="as_json", help="以纯 JSON 格式输出全部检测结果")
    args = parser.parse_args(argv)

    try:
        report = run_batch_clash_check(
            profile_path=args.profile,
            mihomo_bin=args.mihomo_bin,
            data_dir=args.data_dir,
            workers=args.workers,
            timeout=args.timeout,
            include_regex=args.include,
            exclude_regex=args.exclude,
            ip_version=args.ip_version,
            quiet=args.as_json,
        )
    except Exception as exc:
        print(f"批量检测失败: {exc}", file=sys.stderr)
        return 1

    saved_paths = None
    if not args.no_export:
        out_dir = args.output_dir or os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports")
        saved_paths = save_reports(report, out_dir)

    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_summary(report, saved_paths=saved_paths)
    return 0


if __name__ == "__main__":
    sys.exit(main())
