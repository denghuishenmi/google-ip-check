export type Verdict = "CLEAN" | "INCOMPLETE" | "SPLIT" | "PARTIAL_CN" | "RESTRICTED" | "ERROR";

export const VERDICT_META: Record<Verdict, { label: string; order: number }> = {
  CLEAN: { label: "全线真纯净", order: 0 },
  INCOMPLETE: { label: "偶发超时(无送中)", order: 1 },
  SPLIT: { label: "多线分裂", order: 2 },
  PARTIAL_CN: { label: "已送中(CN)", order: 3 },
  RESTRICTED: { label: "地区/AI受限", order: 4 },
  ERROR: { label: "不可用/全超时", order: 5 },
};

export interface ProbeOutcome {
  ok: boolean;
  value: unknown;
  error: string | null;
  latency_ms: number | null;
  raw: Record<string, unknown>;
}

export interface NodeResult {
  node: string;
  delay_ms: number | null;
  verdict: Verdict;
  verdict_label: string;
  reasons: string[];
  info_notes: string[];
  cf_loc: string | null;
  cf_ip: string | null;
  google_seen_ip: string | null;
  accounts: string | null;
  policies: string | null;
  play: string | null;
  gemini: string | null;
  gemini_available: boolean | null;
  youtube: string | null;
  home: string | null;
  openai_available: boolean | null;
  probes: Record<string, ProbeOutcome>;
}

export interface SharedCluster {
  cluster_id: string;
  google_seen_ip: string;
  count: number;
  verdicts: Record<string, number>;
  nodes: string[];
}

export interface BatchCounts {
  CLEAN: number;
  PARTIAL_CN: number;
  RESTRICTED: number;
  INCOMPLETE: number;
  SPLIT: number;
  INCOMPLETE_OR_SPLIT: number;
  ERROR: number;
}

export interface RegionStat {
  code: string;
  total: number;
  clean: number;
  partial_cn: number;
  avg_delay_ms: number | null;
}

export interface LatencyStats {
  min_ms: number | null;
  median_ms: number | null;
  p95_ms: number | null;
  avg_ms: number | null;
  fast_count: number;
  medium_count: number;
  slow_count: number;
  timeout_count: number;
}

export interface BatchAnalytics {
  clean_rate: number;
  cn_rate: number;
  available_rate: number;
  unique_google_exits: number;
  shared_cluster_count: number;
  top_regions: RegionStat[];
  latency: LatencyStats;
}

export interface HistoryTrendPoint {
  run_id: string;
  generated_at: string;
  profile_name: string;
  total_tested: number;
  clean: number;
  partial_cn: number;
  restricted: number;
  clean_rate: number;
  cn_rate: number;
  median_delay_ms: number | null;
  elapsed_seconds: number;
}

export interface BatchReport {
  run_id: string;
  generated_at: string;
  profile_name: string;
  profile_path: string | null;
  elapsed_seconds: number;
  total_tested: number;
  skipped_info_nodes: number;
  workers: number;
  timeout: number;
  ip_version: string;
  include_regex: string;
  exclude_regex: string;
  cancelled: boolean;
  is_retry: boolean;
  parent_run_id: string | null;
  counts: BatchCounts;
  analytics?: BatchAnalytics | null;
  clean_node_names: string[];
  verified_whitelist_regex: string;
  shared_google_exit_clusters: SharedCluster[];
  nodes: NodeResult[];
}

export interface BatchSummaryRow {
  run_id: string;
  generated_at: string;
  profile_name: string;
  elapsed_seconds: number;
  total_tested: number;
  cancelled: boolean;
  is_retry: boolean;
  counts: BatchCounts;
  clean_rate?: number;
  median_delay_ms?: number | null;
}

export interface SingleProbeSummary {
  per_service_codes: Record<string, string>;
  core_codes?: string[];
  unique_codes: string[];
  consistent: boolean;
  youtube_split_only?: boolean;
  dual_exit: boolean;
  rotating_pool: boolean;
  distinct_ips: string[];
  warnings: string[];
  info_notes?: string[];
}

export interface StateDiff {
  enabled: boolean;
  first_run: boolean;
  changes: Array<{ field: string; old: string | null; new: string | null }>;
}

export interface SingleProbeReport {
  run_id: string;
  generated_at: string;
  target_label: string;
  proxy_used: string | null;
  elapsed_seconds: number;
  results: Record<string, Record<string, unknown>>;
  method1_appengine: Record<string, unknown> | null;
  method2_maps_geolocation: Record<string, unknown> | null;
  summary: SingleProbeSummary;
  state_diff: StateDiff;
}

export interface NodeDiffEntry {
  node: string;
  old_verdict: Verdict | null;
  new_verdict: Verdict | null;
  old_regions: Record<string, string | null>;
  new_regions: Record<string, string | null>;
  old_delay_ms: number | null;
  new_delay_ms: number | null;
  detail: string;
}

export interface BatchDiffReport {
  base_run_id: string;
  target_run_id: string;
  base_at: string;
  target_at: string;
  base_profile: string;
  target_profile: string;
  regressed_to_cn: NodeDiffEntry[];
  became_clean: NodeDiffEntry[];
  restricted_changes: NodeDiffEntry[];
  region_changed: NodeDiffEntry[];
  delay_changes: NodeDiffEntry[];
  added: NodeDiffEntry[];
  removed: NodeDiffEntry[];
}

export interface ScanEvent {
  event: "started" | "delay_ready" | "node_started" | "node_done" | "probe_done" | "progress" | "completed" | "cancelled" | "error";
  job_id: string;
  ts: number;
  data: Record<string, unknown>;
}

export interface EnvInfo {
  python_version: string;
  platform: string;
  clash_dir: string | null;
  active_profile_name: string | null;
  active_profile_path: string | null;
  mihomo_bin: string | null;
  mihomo_version: string | null;
  default_script_path: string | null;
  available_profiles: Array<{ name: string; path: string; is_active: string }>;
  ready_for_batch: boolean;
  warnings: string[];
}

export interface AppSettings {
  default_script_path: string;
  default_workers: number;
  default_timeout: number;
  default_ip_version: "ipv4" | "dual" | "ipv6" | "ipv4-prefer" | "ipv6-prefer";
  auto_export_reports: boolean;
  mask_keywords: string[];
  theme: "system" | "light" | "dark";
}

export interface ScriptPreviewRequest {
  target_path: string;
  regex: string;
  pattern_mode: "anchor" | "variable" | "custom_regex";
  variable_name: string;
  custom_pattern: string;
  group_name: string;
}

export interface ScriptPreviewResponse {
  target_path: string;
  matched: boolean;
  pattern_mode: string;
  message: string;
  base_sha256: string;
  diff_text: string;
  changed: boolean;
  snippet: string;
}

export interface ScriptBackupEntry {
  backup_id: string;
  filename: string;
  target_path: string;
  created_at: string;
  size_bytes: number;
}

export interface ScriptApplyResponse {
  ok: boolean;
  target_path: string;
  backup: ScriptBackupEntry | null;
  new_sha256: string;
  message: string;
}
