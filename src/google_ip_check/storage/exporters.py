"""多格式报告导出器：Markdown（补齐 play 与共享出口簇）、JSON 与防 XSS 自包含静态 HTML。"""

from __future__ import annotations

import datetime
import html
from pathlib import Path

from ..models import BatchReport
from ..privacy import DeterministicMasker

APP_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_REPORTS_DIR = APP_ROOT / "reports"

VERDICT_BADGE_CSS = {
    "CLEAN": "background:#dcfce7;color:#166534;border:1px solid #bbf7d0",
    "INCOMPLETE": "background:#fef9c3;color:#854d0e;border:1px solid #fef08a",
    "SPLIT": "background:#f3e8ff;color:#6b21a8;border:1px solid #e9d5ff",
    "PARTIAL_CN": "background:#fee2e2;color:#991b1b;border:1px solid #fecaca",
    "RESTRICTED": "background:#ffedd5;color:#9a3412;border:1px solid #fed7aa",
    "ERROR": "background:#e2e8f0;color:#334155;border:1px solid #cbd5e1",
}


def _md_cell(text: str | None) -> str:
    return str(text if text is not None else "-").replace("|", "\\|").replace("\n", " ")


def render_markdown_report(report: BatchReport, *, masked: bool = False, mask_keywords: list[str] | None = None) -> str:
    r = DeterministicMasker(mask_keywords).mask_batch_report(report) if masked else report
    c = r.counts
    title_suffix = "（脱敏分享版）" if masked else ""
    lines = [
        f"# Clash 全节点谷歌与 OpenAI 纯净度批量体检报告{title_suffix}",
        "",
        f"- **检测时间**：{r.generated_at}",
        f"- **订阅名称**：`{r.profile_name}`",
        f"- **测试节点总数**：{r.total_tested} 个（耗时 {r.elapsed_seconds} 秒{'，已提前中断' if r.cancelled else ''}）",
        f"- **分类汇总**：全线真纯净 **{c.CLEAN}** 个｜已送中(CN) **{c.PARTIAL_CN}** 个｜地区或 AI 受限 **{c.RESTRICTED}** 个｜偶发超时/分裂 **{c.INCOMPLETE_OR_SPLIT}** 个｜不可用 **{c.ERROR}** 个",
        "",
        "## 一、全线真纯净节点（可直接放进 `💎 纯净节点`）",
        "",
    ]

    clean_rows = [x for x in r.nodes if x.verdict == "CLEAN"]
    if clean_rows:
        lines.append("| 节点名称 | 204 延迟 | CF | 登录 | 条款 | 商店 | Gemini | 影音 | 首页 | OpenAI | 谷歌所见出口 |")
        lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |")
        for x in clean_rows:
            d = f"{x.delay_ms}ms" if x.delay_ms is not None else "-"
            lines.append(
                f"| `{_md_cell(x.node)}` | `{d}` | `{x.cf_loc or '-'}` | `{x.accounts or '-'}` | `{x.policies or '-'}` | "
                f"`{x.play or '-'}` | `{x.gemini or '-'}` | `{x.youtube or '-'}` | `{x.home or '-'}` | `OK` | `{x.google_seen_ip or '-'}` |"
            )
        lines.extend(
            [
                "",
                "### 可直接复用的白名单正则（`Script.js`）",
                "",
                "```text",
                r.verified_whitelist_regex,
                "```",
            ]
        )
    else:
        lines.append("本次未检测到全线一致且 OpenAI 可用的真纯净节点。")

    if r.shared_google_exit_clusters:
        lines.extend(["", "## 二、共享谷歌出口聚合检测（识别机场后端共享落地）", ""])
        for cl in r.shared_google_exit_clusters:
            sample = "、".join(f"`{_md_cell(n)}`" for n in cl.nodes[:6])
            more = f" 等共 {cl.count} 个节点" if cl.count > 6 else f"（共 {cl.count} 个节点）"
            v_desc = " / ".join(f"{k}:{v}" for k, v in cl.verdicts.items())
            lines.append(f"- `{cl.cluster_id}` 共享出口 `{cl.google_seen_ip}` [{v_desc}]：{sample}{more}")

    lines.extend(
        [
            "",
            "## 三、全量节点明细表",
            "",
            "| 评级 | 节点名称 | 204 延迟 | CF | 登录 | 条款 | 商店 | Gemini | 影音 | 首页 | OpenAI | 诊断说明 |",
            "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
        ]
    )
    for x in r.nodes:
        d = f"{x.delay_ms}ms" if x.delay_ms is not None else "超时"
        oai = "OK" if x.openai_available else ("NO" if x.openai_available is False else "-")
        diag = "；".join(x.reasons + x.info_notes)
        lines.append(
            f"| {x.verdict_label} | `{_md_cell(x.node)}` | `{d}` | `{x.cf_loc or '-'}` | `{x.accounts or '-'}` | "
            f"`{x.policies or '-'}` | `{x.play or '-'}` | `{x.gemini or '-'}` | `{x.youtube or '-'}` | `{x.home or '-'}` | `{oai}` | {_md_cell(diag)} |"
        )
    lines.append("")
    return "\n".join(lines)


def render_html_report(report: BatchReport, *, masked: bool = False, mask_keywords: list[str] | None = None) -> str:
    """生成严格 HTML 转义、零外联依赖、带 CSP 策略的单文件静态报告。"""
    r = DeterministicMasker(mask_keywords).mask_batch_report(report) if masked else report
    esc = html.escape
    c = r.counts

    cluster_html = ""
    if r.shared_google_exit_clusters:
        items = []
        for cl in r.shared_google_exit_clusters:
            verdict_tags = " · ".join(f"{esc(k)}: {v}" for k, v in cl.verdicts.items())
            node_pills = "".join(f'<span class="pill">{esc(n)}</span>' for n in cl.nodes)
            items.append(
                f'<div class="cluster"><div><strong>{esc(cl.cluster_id)}</strong> '
                f'<code>{esc(cl.google_seen_ip)}</code> <span class="muted">({cl.count} 节点 | {verdict_tags})</span></div>'
                f'<div class="pills">{node_pills}</div></div>'
            )
        cluster_html = f'<section><h2>共享谷歌出口聚合检测</h2>{"".join(items)}</section>'

    rows_html = []
    for x in r.nodes:
        badge_css = VERDICT_BADGE_CSS.get(x.verdict, VERDICT_BADGE_CSS["ERROR"])
        d = f"{x.delay_ms}ms" if x.delay_ms is not None else "超时"
        oai = "OK" if x.openai_available else ("NO" if x.openai_available is False else "-")
        diag = "；".join(x.reasons + x.info_notes)
        rows_html.append(
            "<tr>"
            f'<td><span class="badge" style="{badge_css}">{esc(x.verdict_label)}</span></td>'
            f'<td class="node">{esc(x.node)}</td>'
            f'<td class="num">{esc(d)}</td>'
            f'<td class="mono">{esc(x.cf_loc or "-")}</td>'
            f'<td class="mono">{esc(x.accounts or "-")}</td>'
            f'<td class="mono">{esc(x.policies or "-")}</td>'
            f'<td class="mono">{esc(x.play or "-")}</td>'
            f'<td class="mono">{esc(x.gemini or "-")}</td>'
            f'<td class="mono">{esc(x.youtube or "-")}</td>'
            f'<td class="mono">{esc(x.home or "-")}</td>'
            f'<td class="mono">{esc(oai)}</td>'
            f'<td class="mono">{esc(x.google_seen_ip or "-")}</td>'
            f'<td>{esc(diag)}</td>'
            "</tr>"
        )

    title = f"Clash 批量体检报告{' (脱敏)' if masked else ''} - {r.profile_name}"
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';" />
<title>{esc(title)}</title>
<style>
  :root {{ color-scheme: light dark; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", sans-serif; }}
  body {{ margin: 0; padding: 24px; background: #f8fafc; color: #0f172a; line-height: 1.5; }}
  @media (prefers-color-scheme: dark) {{
    body {{ background: #0b1120; color: #e2e8f0; }}
    .card, section, table {{ background: #111827 !important; border-color: #1f2937 !important; }}
    th {{ background: #1e293b !important; color: #cbd5e1 !important; }}
    tr:hover td {{ background: #1f2937 !important; }}
    .pill, code, pre {{ background: #1e293b !important; border-color: #334155 !important; }}
  }}
  .wrap {{ max-width: 1440px; margin: 0 auto; }}
  h1 {{ font-size: 20px; margin: 0 0 6px; }}
  h2 {{ font-size: 15px; margin: 0 0 12px; }}
  .muted {{ color: #64748b; font-size: 13px; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin: 18px 0; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px; }}
  .kpi-num {{ font-size: 26px; font-weight: 700; font-variant-numeric: tabular-nums; margin-top: 4px; }}
  section {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 16px; margin-bottom: 16px; }}
  pre {{ background: #f1f5f9; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; overflow-x: auto; font-size: 12px; }}
  .table-wrap {{ overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; background: #fff; }}
  th, td {{ padding: 8px 10px; border-bottom: 1px solid #e2e8f0; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; position: sticky; top: 0; white-space: nowrap; font-weight: 600; }}
  .node {{ font-weight: 500; min-width: 180px; }}
  .num, .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-variant-numeric: tabular-nums; white-space: nowrap; }}
  .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; white-space: nowrap; }}
  .cluster {{ padding: 10px 0; border-bottom: 1px dashed #cbd5e1; }}
  .cluster:last-child {{ border-bottom: none; }}
  .pills {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }}
  .pill {{ font-size: 11px; background: #f1f5f9; border: 1px solid #e2e8f0; padding: 2px 8px; border-radius: 6px; }}
  code {{ background: #f1f5f9; padding: 1px 6px; border-radius: 4px; font-size: 12px; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>{esc(title)}</h1>
  <div class="muted">检测时间：{esc(r.generated_at)} · 耗时：{r.elapsed_seconds}s · 节点数：{r.total_tested} · 并发：{r.workers} · 协议：{esc(r.ip_version)}</div>
  <div class="kpis">
    <div class="card"><div class="muted">全线真纯净</div><div class="kpi-num" style="color:#16a34a">{c.CLEAN}</div></div>
    <div class="card"><div class="muted">已送中(CN)</div><div class="kpi-num" style="color:#dc2626">{c.PARTIAL_CN}</div></div>
    <div class="card"><div class="muted">地区/AI受限</div><div class="kpi-num" style="color:#ea580c">{c.RESTRICTED}</div></div>
    <div class="card"><div class="muted">超时/分裂</div><div class="kpi-num" style="color:#9333ea">{c.INCOMPLETE_OR_SPLIT}</div></div>
    <div class="card"><div class="muted">不可用</div><div class="kpi-num" style="color:#64748b">{c.ERROR}</div></div>
  </div>
  <section>
    <h2>可复用白名单正则（Script.js）</h2>
    <pre>{esc(r.verified_whitelist_regex or "（无全线真纯净节点）")}</pre>
  </section>
  {cluster_html}
  <section>
    <h2>全量节点明细</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr><th>评级</th><th>节点名称</th><th>延迟</th><th>CF</th><th>登录</th><th>条款</th><th>商店</th><th>Gemini</th><th>影音</th><th>首页</th><th>OpenAI</th><th>谷歌所见出口</th><th>诊断说明</th></tr>
        </thead>
        <tbody>{"".join(rows_html)}</tbody>
      </table>
    </div>
  </section>
</div>
</body>
</html>
"""


def save_batch_exports(
    report: BatchReport,
    output_dir: Path | None = None,
    *,
    masked: bool = False,
    mask_keywords: list[str] | None = None,
) -> dict[str, str]:
    out = output_dir or DEFAULT_REPORTS_DIR
    out.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    suffix = "_masked" if masked else ""
    export_obj = DeterministicMasker(mask_keywords).mask_batch_report(report) if masked else report

    md_text = render_markdown_report(report, masked=masked, mask_keywords=mask_keywords)
    html_text = render_html_report(report, masked=masked, mask_keywords=mask_keywords)
    json_text = export_obj.model_dump_json(indent=2)

    paths = {
        "md": out / f"clash_batch_{ts}{suffix}.md",
        "json": out / f"clash_batch_{ts}{suffix}.json",
        "html": out / f"clash_batch_{ts}{suffix}.html",
    }
    for p, content in ((paths["md"], md_text), (paths["json"], json_text), (paths["html"], html_text)):
        p.write_text(content, encoding="utf-8")

    if not masked:
        (out / "latest_clash_report.md").write_text(md_text, encoding="utf-8")
        (out / "latest_clash_report.json").write_text(json_text, encoding="utf-8")
        (out / "latest_clash_report.html").write_text(html_text, encoding="utf-8")

    return {k: str(v) for k, v in paths.items()}
