import type {
  AppSettings,
  BatchDiffReport,
  BatchReport,
  BatchSummaryRow,
  EnvInfo,
  HistoryTrendPoint,
  ScanEvent,
  ScriptApplyResponse,
  ScriptBackupEntry,
  ScriptPreviewRequest,
  ScriptPreviewResponse,
  SingleProbeReport,
} from "./types";

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, {
    credentials: "same-origin",
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers ?? {}),
    },
    ...init,
  });
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const data = (await resp.json()) as { detail?: string };
      if (data.detail) detail = data.detail;
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail);
  }
  return (await resp.json()) as T;
}

export const api = {
  getEnv: () => req<EnvInfo>("/api/env"),
  getSettings: () => req<AppSettings>("/api/settings"),
  saveSettings: (body: AppSettings) => req<AppSettings>("/api/settings", { method: "PUT", body: JSON.stringify(body) }),
  uploadProfile: async (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<{ upload_id: string; filename: string }>("/api/profile/upload", { method: "POST", body: fd });
  },
  getActiveScan: () => req<{ job_id: string | null; kind: string | null }>("/api/scans/active"),
  startBatch: (body: Record<string, unknown>) =>
    req<{ job_id: string; kind: string }>("/api/scans/batch", { method: "POST", body: JSON.stringify(body) }),
  startRetry: (body: Record<string, unknown>) =>
    req<{ job_id: string; kind: string }>("/api/scans/retry", { method: "POST", body: JSON.stringify(body) }),
  startSingle: (body: Record<string, unknown>) =>
    req<{ job_id: string; kind: string }>("/api/scans/single", { method: "POST", body: JSON.stringify(body) }),
  cancelScan: (jobId: string) => req<{ ok: boolean }>(`/api/scans/${encodeURIComponent(jobId)}/cancel`, { method: "POST" }),
  listBatches: (limit = 50) => req<BatchSummaryRow[]>(`/api/history/batches?limit=${limit}`),
  getTrends: (limit = 20) => req<HistoryTrendPoint[]>(`/api/history/trends?limit=${limit}`),
  getBatch: (runId: string) => req<BatchReport>(`/api/history/batches/${encodeURIComponent(runId)}`),
  deleteBatch: (runId: string) => req<{ ok: boolean }>(`/api/history/batches/${encodeURIComponent(runId)}`, { method: "DELETE" }),
  listSingles: (limit = 20) => req<SingleProbeReport[]>(`/api/history/singles?limit=${limit}`),
  diffBatches: (base: string, target: string) =>
    req<BatchDiffReport>(`/api/history/diff?base=${encodeURIComponent(base)}&target=${encodeURIComponent(target)}`),
  downloadExport: async (runId: string, format: "html" | "md" | "json", masked: boolean) => {
    const url = `/api/history/batches/${encodeURIComponent(runId)}/export?format=${format}&masked=${masked}`;
    const resp = await fetch(url, { method: "POST", credentials: "same-origin" });
    if (!resp.ok) throw new Error(`导出失败 (HTTP ${resp.status})`);
    const blob = await resp.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${runId}${masked ? "_masked" : ""}.${format}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(a.href);
  },
  previewScript: (body: ScriptPreviewRequest) =>
    req<ScriptPreviewResponse>("/api/script/preview", { method: "POST", body: JSON.stringify(body) }),
  applyScript: (body: ScriptPreviewRequest & { expected_sha256: string }) =>
    req<ScriptApplyResponse>("/api/script/apply", { method: "POST", body: JSON.stringify(body) }),
  listBackups: () => req<ScriptBackupEntry[]>("/api/script/backups"),
  rollbackScript: (backupId: string, targetPath?: string) =>
    req<ScriptApplyResponse>("/api/script/rollback", {
      method: "POST",
      body: JSON.stringify({ backup_id: backupId, target_path: targetPath || null }),
    }),
};

export function subscribeScanEvents(jobId: string, onEvent: (ev: ScanEvent) => void, onClosed?: () => void): () => void {
  const es = new EventSource(`/api/scans/${encodeURIComponent(jobId)}/events`, { withCredentials: true });
  const types: ScanEvent["event"][] = [
    "started",
    "delay_ready",
    "node_started",
    "node_done",
    "probe_done",
    "progress",
    "completed",
    "cancelled",
    "error",
  ];
  const handler = (e: MessageEvent) => {
    try {
      const parsed = JSON.parse(e.data) as ScanEvent;
      onEvent(parsed);
      if (parsed.event === "completed" || parsed.event === "cancelled" || parsed.event === "error") {
        es.close();
        onClosed?.();
      }
    } catch {
      // ignore malformed event
    }
  };
  for (const t of types) es.addEventListener(t, handler as EventListener);
  es.onerror = () => {
    es.close();
    onClosed?.();
  };
  return () => es.close();
}
