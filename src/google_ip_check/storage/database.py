"""SQLite 本地历史批次与偏好设置存储（零额外依赖，位于 data/history.db）。"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from ..engine.analytics import ensure_batch_analytics
from ..models import AppSettings, BatchCounts, BatchReport, BatchSummaryRow, SingleProbeReport

APP_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DB_PATH = APP_ROOT / "data" / "history.db"


class HistoryStore:
    """线程安全的轻量 SQLite 持久化层。"""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS batch_runs (
                    run_id TEXT PRIMARY KEY,
                    generated_at TEXT NOT NULL,
                    profile_name TEXT NOT NULL,
                    elapsed_seconds REAL NOT NULL,
                    total_tested INTEGER NOT NULL,
                    cancelled INTEGER NOT NULL DEFAULT 0,
                    is_retry INTEGER NOT NULL DEFAULT 0,
                    counts_json TEXT NOT NULL,
                    report_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_batch_generated ON batch_runs(generated_at DESC);

                CREATE TABLE IF NOT EXISTS single_runs (
                    run_id TEXT PRIMARY KEY,
                    generated_at TEXT NOT NULL,
                    target_label TEXT NOT NULL,
                    elapsed_seconds REAL NOT NULL,
                    report_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_single_generated ON single_runs(generated_at DESC);

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL
                );
                """
            )

    def save_batch(self, report: BatchReport) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO batch_runs
                    (run_id, generated_at, profile_name, elapsed_seconds, total_tested, cancelled, is_retry, counts_json, report_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.run_id,
                    report.generated_at,
                    report.profile_name,
                    report.elapsed_seconds,
                    report.total_tested,
                    int(report.cancelled),
                    int(report.is_retry),
                    report.counts.model_dump_json(),
                    report.model_dump_json(),
                ),
            )

    def list_batches(self, limit: int = 50) -> list[BatchSummaryRow]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT run_id, generated_at, profile_name, elapsed_seconds, total_tested, cancelled, is_retry, counts_json, report_json
                FROM batch_runs
                ORDER BY generated_at DESC, rowid DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        out: list[BatchSummaryRow] = []
        for r in rows:
            counts = BatchCounts.model_validate_json(r["counts_json"])
            total = int(r["total_tested"] or 0)
            clean_rate = round((counts.CLEAN / total) * 100, 1) if total > 0 else 0.0
            median_delay: int | None = None
            try:
                rep_data = json.loads(r["report_json"])
                an = rep_data.get("analytics")
                if isinstance(an, dict) and isinstance(an.get("latency"), dict):
                    median_delay = an["latency"].get("median_ms")
                else:
                    delays = sorted(
                        int(nd["delay_ms"])
                        for nd in rep_data.get("nodes", [])
                        if isinstance(nd, dict) and nd.get("delay_ms") is not None
                    )
                    if delays:
                        median_delay = delays[len(delays) // 2]
            except Exception:
                median_delay = None
            out.append(
                BatchSummaryRow(
                    run_id=r["run_id"],
                    generated_at=r["generated_at"],
                    profile_name=r["profile_name"],
                    elapsed_seconds=r["elapsed_seconds"],
                    total_tested=total,
                    cancelled=bool(r["cancelled"]),
                    is_retry=bool(r["is_retry"]),
                    counts=counts,
                    clean_rate=clean_rate,
                    median_delay_ms=median_delay,
                )
            )
        return out

    def list_recent_batch_reports(self, limit: int = 20) -> list[BatchReport]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT report_json
                FROM batch_runs
                ORDER BY generated_at DESC, rowid DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [ensure_batch_analytics(BatchReport.model_validate_json(r["report_json"])) for r in rows]

    def get_batch(self, run_id: str) -> BatchReport | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT report_json FROM batch_runs WHERE run_id = ?", (run_id,)).fetchone()
        if not row:
            return None
        return ensure_batch_analytics(BatchReport.model_validate_json(row["report_json"]))

    def get_latest_batch(self) -> BatchReport | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT report_json FROM batch_runs ORDER BY generated_at DESC, rowid DESC LIMIT 1"
            ).fetchone()
        if not row:
            return None
        return ensure_batch_analytics(BatchReport.model_validate_json(row["report_json"]))

    def delete_batch(self, run_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM batch_runs WHERE run_id = ?", (run_id,))
            return cur.rowcount > 0

    def save_single(self, report: SingleProbeReport) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO single_runs
                    (run_id, generated_at, target_label, elapsed_seconds, report_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    report.run_id,
                    report.generated_at,
                    report.target_label,
                    report.elapsed_seconds,
                    report.model_dump_json(),
                ),
            )

    def list_singles(self, limit: int = 30) -> list[SingleProbeReport]:
        from ..engine.verdict import build_single_summary

        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT report_json FROM single_runs ORDER BY generated_at DESC, rowid DESC LIMIT ?",
                (limit,),
            ).fetchall()
        reports: list[SingleProbeReport] = []
        for r in rows:
            rep = SingleProbeReport.model_validate_json(r["report_json"])
            if rep.results:
                rep.summary = build_single_summary(rep.results)
            reports.append(rep)
        return reports

    def get_settings(self) -> AppSettings:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT value_json FROM app_settings WHERE key = 'main'").fetchone()
        if not row:
            return AppSettings()
        try:
            return AppSettings.model_validate_json(row["value_json"])
        except Exception:
            return AppSettings()

    def save_settings(self, settings: AppSettings) -> AppSettings:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO app_settings (key, value_json) VALUES ('main', ?)",
                (settings.model_dump_json(),),
            )
        return settings
