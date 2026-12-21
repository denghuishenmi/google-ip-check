"""统一 Pydantic v2 数据模型（OpenAPI 与前端 TypeScript 类型的单一真相源）。"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Verdict = Literal["CLEAN", "INCOMPLETE", "SPLIT", "PARTIAL_CN", "RESTRICTED", "ERROR"]

VERDICT_META: dict[str, tuple[str, int]] = {
    "CLEAN": ("全线真纯净", 0),
    "INCOMPLETE": ("偶发超时(无送中)", 1),
    "SPLIT": ("多线分裂", 2),
    "PARTIAL_CN": ("已送中(CN)", 3),
    "RESTRICTED": ("地区/AI受限", 4),
    "ERROR": ("不可用/全超时", 5),
}


class ProbeOutcome(BaseModel):
    """单项探针执行结果（保留 raw 原始字段与耗时，供抽屉下钻排障）。"""

    ok: bool
    value: Any | None = None
    error: str | None = None
    latency_ms: int | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class NodeResult(BaseModel):
    """批量体检中单个代理节点的完整结果。"""

    node: str
    delay_ms: int | None = None
    verdict: Verdict
    verdict_label: str
    reasons: list[str] = Field(default_factory=list)
    info_notes: list[str] = Field(default_factory=list)
    cf_loc: str | None = None
    cf_ip: str | None = None
    google_seen_ip: str | None = None
    accounts: str | None = None
    policies: str | None = None
    play: str | None = None
    gemini: str | None = None
    gemini_available: bool | None = None
    youtube: str | None = None
    home: str | None = None
    openai_available: bool | None = None
    probes: dict[str, ProbeOutcome] = Field(default_factory=dict)


class SharedCluster(BaseModel):
    """共享谷歌出口聚合簇。"""

    cluster_id: str
    google_seen_ip: str
    count: int
    verdicts: dict[str, int] = Field(default_factory=dict)
    nodes: list[str] = Field(default_factory=list)


class BatchCounts(BaseModel):
    """批量评级计数汇总。"""

    CLEAN: int = 0
    PARTIAL_CN: int = 0
    RESTRICTED: int = 0
    INCOMPLETE: int = 0
    SPLIT: int = 0
    INCOMPLETE_OR_SPLIT: int = 0
    ERROR: int = 0


class RegionStat(BaseModel):
    """按地区聚合的节点统计。"""

    code: str
    total: int = 0
    clean: int = 0
    partial_cn: int = 0
    avg_delay_ms: int | None = None


class LatencyStats(BaseModel):
    """批量延迟分位与档位统计。"""

    min_ms: int | None = None
    median_ms: int | None = None
    p95_ms: int | None = None
    avg_ms: int | None = None
    fast_count: int = 0
    medium_count: int = 0
    slow_count: int = 0
    timeout_count: int = 0


class BatchAnalytics(BaseModel):
    """批量扫描高阶统计（供网页控制台、Rich 与 Textual TUI 复用）。"""

    clean_rate: float = 0.0
    cn_rate: float = 0.0
    available_rate: float = 0.0
    unique_google_exits: int = 0
    shared_cluster_count: int = 0
    top_regions: list[RegionStat] = Field(default_factory=list)
    latency: LatencyStats = Field(default_factory=LatencyStats)


class HistoryTrendPoint(BaseModel):
    """跨批次历史趋势数据点。"""

    run_id: str
    generated_at: str
    profile_name: str
    total_tested: int = 0
    clean: int = 0
    partial_cn: int = 0
    restricted: int = 0
    clean_rate: float = 0.0
    cn_rate: float = 0.0
    median_delay_ms: int | None = None
    elapsed_seconds: float = 0.0


class BatchReport(BaseModel):
    """完整 Clash 批量体检报告。"""

    run_id: str
    generated_at: str
    profile_name: str
    profile_path: str | None = None
    elapsed_seconds: float = 0.0
    total_tested: int = 0
    skipped_info_nodes: int = 0
    workers: int = 8
    timeout: int = 9
    ip_version: str = "ipv4"
    include_regex: str = ""
    exclude_regex: str = ""
    cancelled: bool = False
    is_retry: bool = False
    parent_run_id: str | None = None
    counts: BatchCounts = Field(default_factory=BatchCounts)
    analytics: BatchAnalytics | None = None
    clean_node_names: list[str] = Field(default_factory=list)
    verified_whitelist_regex: str = ""
    shared_google_exit_clusters: list[SharedCluster] = Field(default_factory=list)
    nodes: list[NodeResult] = Field(default_factory=list)


class BatchSummaryRow(BaseModel):
    """历史批次列表轻量摘要。"""

    run_id: str
    generated_at: str
    profile_name: str
    elapsed_seconds: float
    total_tested: int
    cancelled: bool = False
    is_retry: bool = False
    counts: BatchCounts
    clean_rate: float = 0.0
    median_delay_ms: int | None = None


class SingleProbeSummary(BaseModel):
    """单出口综合体检结论。"""

    per_service_codes: dict[str, str] = Field(default_factory=dict)
    core_codes: list[str] = Field(default_factory=list)
    unique_codes: list[str] = Field(default_factory=list)
    consistent: bool = False
    youtube_split_only: bool = False
    dual_exit: bool = False
    rotating_pool: bool = False
    distinct_ips: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    info_notes: list[str] = Field(default_factory=list)


class StateChange(BaseModel):
    """单出口历史状态变动条目。"""

    field: str
    old: str | None = None
    new: str | None = None


class StateDiff(BaseModel):
    """单出口历史快照比对。"""

    enabled: bool = True
    first_run: bool = False
    changes: list[StateChange] = Field(default_factory=list)


class SingleProbeReport(BaseModel):
    """单出口深度体检报告（兼容方案 3 + 可选方案 1/2）。"""

    run_id: str
    generated_at: str
    target_label: str = "当前出口"
    proxy_used: str | None = None
    elapsed_seconds: float = 0.0
    results: dict[str, dict[str, Any]] = Field(default_factory=dict)
    method1_appengine: dict[str, Any] | None = None
    method2_maps_geolocation: dict[str, Any] | None = None
    summary: SingleProbeSummary = Field(default_factory=SingleProbeSummary)
    state_diff: StateDiff = Field(default_factory=StateDiff)


class NodeDiffEntry(BaseModel):
    """跨批次单节点对比条目。"""

    node: str
    old_verdict: Verdict | None = None
    new_verdict: Verdict | None = None
    old_regions: dict[str, str | None] = Field(default_factory=dict)
    new_regions: dict[str, str | None] = Field(default_factory=dict)
    old_delay_ms: int | None = None
    new_delay_ms: int | None = None
    detail: str = ""


class BatchDiffReport(BaseModel):
    """跨批次漂移对比报告。"""

    base_run_id: str
    target_run_id: str
    base_at: str
    target_at: str
    base_profile: str
    target_profile: str
    regressed_to_cn: list[NodeDiffEntry] = Field(default_factory=list)
    became_clean: list[NodeDiffEntry] = Field(default_factory=list)
    restricted_changes: list[NodeDiffEntry] = Field(default_factory=list)
    region_changed: list[NodeDiffEntry] = Field(default_factory=list)
    delay_changes: list[NodeDiffEntry] = Field(default_factory=list)
    added: list[NodeDiffEntry] = Field(default_factory=list)
    removed: list[NodeDiffEntry] = Field(default_factory=list)


class ScanEvent(BaseModel):
    """SSE 与 CLI 统一事件信封。"""

    event: Literal[
        "started",
        "delay_ready",
        "node_started",
        "node_done",
        "probe_done",
        "progress",
        "completed",
        "cancelled",
        "error",
    ]
    job_id: str
    ts: float
    data: dict[str, Any] = Field(default_factory=dict)


class BatchScanRequest(BaseModel):
    """启动批量扫描请求体。"""

    profile_path: str | None = None
    upload_id: str | None = None
    mihomo_bin: str | None = None
    workers: int = Field(default=8, ge=1, le=16)
    timeout: int = Field(default=9, ge=3, le=30)
    include_regex: str = ""
    exclude_regex: str = ""
    ip_version: Literal["ipv4", "dual", "ipv6", "ipv4-prefer", "ipv6-prefer"] = "ipv4"
    retry_incomplete: bool = True
    export_reports: bool = True


class RetryScanRequest(BaseModel):
    """增量重测请求体。"""

    parent_run_id: str
    node_names: list[str] = Field(default_factory=list)
    preset: Literal["custom", "incomplete_or_error", "non_clean"] = "incomplete_or_error"
    workers: int = Field(default=6, ge=1, le=16)
    timeout: int = Field(default=12, ge=3, le=35)
    profile_path: str | None = None
    upload_id: str | None = None
    ip_version: Literal["ipv4", "dual", "ipv6", "ipv4-prefer", "ipv6-prefer"] = "ipv4"


class SingleScanRequest(BaseModel):
    """单出口深度体检请求体（方案 1/2 凭据仅当次内存使用，绝不落盘）。"""

    mode: Literal["local", "proxy", "clash_node"] = "local"
    proxy: str | None = None
    node_name: str | None = None
    profile_path: str | None = None
    upload_id: str | None = None
    timeout: int = Field(default=20, ge=5, le=60)
    ip_version: Literal["ipv4", "dual", "ipv6", "ipv4-prefer", "ipv6-prefer"] = "ipv4"
    appengine_url: str | None = None
    maps_key: str | None = None
    track_state: bool = True


class EnvInfo(BaseModel):
    """本地运行环境自检信息。"""

    python_version: str
    platform: str
    clash_dir: str | None = None
    active_profile_name: str | None = None
    active_profile_path: str | None = None
    mihomo_bin: str | None = None
    mihomo_version: str | None = None
    default_script_path: str | None = None
    available_profiles: list[dict[str, str]] = Field(default_factory=list)
    ready_for_batch: bool = False
    warnings: list[str] = Field(default_factory=list)


class AppSettings(BaseModel):
    """本地偏好设置（不包含任何 API 密钥或订阅 URL）。"""

    default_script_path: str = ""
    default_workers: int = Field(default=8, ge=1, le=16)
    default_timeout: int = Field(default=9, ge=3, le=30)
    default_ip_version: Literal["ipv4", "dual", "ipv6", "ipv4-prefer", "ipv6-prefer"] = "ipv4"
    auto_export_reports: bool = True
    mask_keywords: list[str] = Field(default_factory=list)
    theme: Literal["system", "light", "dark"] = "system"


class ScriptPreviewRequest(BaseModel):
    """Script.js Diff 预览请求。"""

    target_path: str
    regex: str
    pattern_mode: Literal["anchor", "variable", "custom_regex"] = "anchor"
    variable_name: str = "GOOGLE_CLEAN_REGEX"
    custom_pattern: str = ""
    group_name: str = "💎 纯净节点"


class ScriptPreviewResponse(BaseModel):
    """Script.js Unified Diff 预览响应。"""

    target_path: str
    matched: bool
    pattern_mode: str
    message: str
    base_sha256: str
    diff_text: str
    changed: bool
    snippet: str


class ScriptApplyRequest(ScriptPreviewRequest):
    """确认写回 Script.js 请求（强制携带预期 SHA256 防并发覆盖）。"""

    expected_sha256: str


class ScriptBackupEntry(BaseModel):
    """Script.js 自动备份记录。"""

    backup_id: str
    filename: str
    target_path: str
    created_at: str
    size_bytes: int


class ScriptApplyResponse(BaseModel):
    """Script.js 写入结果。"""

    ok: bool
    target_path: str
    backup: ScriptBackupEntry | None = None
    new_sha256: str
    message: str


class ScriptRollbackRequest(BaseModel):
    """从备份回滚 Script.js 请求。"""

    backup_id: str
    target_path: str | None = None


class JobStartResponse(BaseModel):
    """异步任务启动响应。"""

    job_id: str
    kind: Literal["batch", "retry", "single"]
    status: str = "running"
