"""一键汇总运行入口：自动运行免密钥方案，并支持一键并发批量检测 Clash 全部节点。

用法示例：
    python run_all.py
    python run_all.py --clash-all
    python run_all.py --clash-all --include "美国|新加坡|日本" --exclude "免费|下载专用"
    python run_all.py --proxy http://127.0.0.1:7890
    python run_all.py --json
    python run_all.py --appengine-url https://你的项目.appspot.com --maps-key 你的密钥
"""

import argparse
import json
import os
import sys

from batch_clash_check import print_summary as print_batch_summary, run_batch_clash_check, save_reports
from method1_appengine.client import check_via_appengine, print_result as print_m1
from method2_geolocation_api import check_via_maps_geolocation, print_result as print_m2
from method3_no_key_probe import print_result as print_m3, run_no_key_probe


def main() -> int:
    parser = argparse.ArgumentParser(description="一键运行三种谷歌出口归属地验证方案")
    parser.add_argument(
        "--proxy",
        default=os.environ.get("CHECK_PROXY", "").strip() or None,
        help="可选代理地址，例如 http://127.0.0.1:7890（不填则自动沿用系统代理）",
    )
    parser.add_argument(
        "--appengine-url",
        default=os.environ.get("APPENGINE_CHECK_URL", "").strip() or None,
        help="方案 1：已部署的谷歌应用引擎地址（可选）",
    )
    parser.add_argument(
        "--maps-key",
        default=os.environ.get("GOOGLE_MAPS_API_KEY", "").strip() or None,
        help="方案 2：谷歌地图地理定位接口密钥（可选）",
    )
    parser.add_argument("--timeout", type=int, default=35, help="请求超时秒数，默认 35")
    parser.add_argument("--json", action="store_true", dest="as_json", help="以标准结构化数据格式输出全部结果")
    parser.add_argument("--no-state", action="store_true", help="禁用方案 3 的本地历史快照比对与写入")
    parser.add_argument("--clash-all", action="store_true", help="启动隔离多端口沙盒，并发批量检测 Clash 订阅内的全部节点")
    parser.add_argument("--profile", default=None, help="配合 --clash-all：手动指定 Clash 订阅 YAML 路径")
    parser.add_argument("--mihomo-bin", default=None, help="配合 --clash-all：手动指定 verge-mihomo / mihomo 路径")
    parser.add_argument("--include", default="", help="配合 --clash-all：仅检测匹配该正则的节点")
    parser.add_argument("--exclude", default="", help="配合 --clash-all：跳过匹配该正则的节点")
    parser.add_argument("--workers", type=int, default=8, help="配合 --clash-all：并发沙盒端口数（默认 8）")
    parser.add_argument("--node-timeout", type=int, default=9, help="配合 --clash-all：单节点单项限时秒数（默认 9）")
    parser.add_argument("--no-export", action="store_true", help="配合 --clash-all：不自动导出 reports/ 报告文件")
    args = parser.parse_args()

    if args.clash_all:
        try:
            report = run_batch_clash_check(
                profile_path=args.profile,
                mihomo_bin=args.mihomo_bin,
                workers=args.workers,
                timeout=args.node_timeout,
                include_regex=args.include,
                exclude_regex=args.exclude,
                quiet=args.as_json,
            )
        except Exception as exc:
            print(f"批量检测失败: {exc}", file=sys.stderr)
            return 1
        saved = None
        if not args.no_export:
            out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports")
            saved = save_reports(report, out_dir)
        if args.as_json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print_batch_summary(report, saved_paths=saved)
        return 0

    if not args.as_json:
        if args.proxy:
            print(f"使用指定代理: {args.proxy}", flush=True)
        else:
            print("未指定代理参数，将自动使用系统默认网络/系统代理。", flush=True)
        print("正在并发探测谷歌全系与跨大厂基准服务，请稍候...\n", flush=True)

    output = {}

    # 方案 3：免密钥，始终立即运行
    m3_res = run_no_key_probe(
        proxy=args.proxy,
        timeout=args.timeout,
        track_state=not args.as_json and not args.no_state,
    )
    output["method3_no_key_probe"] = m3_res
    if not args.as_json:
        print_m3(m3_res)
        print()

    # 方案 2：有密钥则运行
    if args.maps_key:
        m2_res = check_via_maps_geolocation(args.maps_key, proxy=args.proxy, timeout=args.timeout)
        output["method2_maps_geolocation"] = m2_res
        if not args.as_json:
            print_m2(m2_res)
            print()
    elif not args.as_json:
        print("【方案 2】未传入 --maps-key（或环境变量 GOOGLE_MAPS_API_KEY），已跳过。")

    # 方案 1：有自建地址则运行
    if args.appengine_url:
        m1_res = check_via_appengine(args.appengine_url, proxy=args.proxy, timeout=args.timeout)
        output["method1_appengine"] = m1_res
        if not args.as_json:
            print_m1(m1_res)
            print()
    elif not args.as_json:
        print("【方案 1】未传入 --appengine-url（或环境变量 APPENGINE_CHECK_URL），已跳过。")

    if args.as_json:
        print(json.dumps(output, ensure_ascii=False, indent=2))

    return 0


if __name__ == "__main__":
    sys.exit(main())
