"""隔离 Mihomo 沙盒异步生命周期管理（端口冲突自动重试 + 跨平台无弹窗退出清理）。"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import socket
import subprocess
import tempfile
import urllib.parse
from typing import Any

import httpx

from ..probes.constants import INFO_NODE_PATTERN


def pick_free_ports(count: int) -> list[int]:
    socks: list[socket.socket] = []
    ports: list[int] = []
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


class MihomoSandbox:
    """为并发探测启动独立临时 Mihomo 进程，全程零干扰桌面代理。"""

    def __init__(
        self,
        profile_path: str,
        mihomo_bin: str,
        *,
        workers: int = 8,
        ip_version: str = "ipv4",
        clash_dir: str | None = None,
    ) -> None:
        self.profile_path = os.path.abspath(profile_path)
        self.mihomo_bin = mihomo_bin
        self.workers = max(1, min(int(workers), 16))
        self.ip_version = ip_version
        self.clash_dir = clash_dir
        self.iso_dir: str | None = None
        self.ctrl_port: int = 0
        self.worker_ports: list[int] = []
        self._proc: subprocess.Popen[bytes] | None = None
        self._ctrl_client: httpx.AsyncClient | None = None

    def worker_proxy_url(self, worker_idx: int) -> str:
        return f"http://127.0.0.1:{self.worker_ports[worker_idx]}"

    def worker_group_name(self, worker_idx: int) -> str:
        return f"WORKER_{worker_idx}"

    def _write_config(self, iso_dir: str, ctrl_port: int, worker_ports: list[int]) -> str:
        abs_profile = self.profile_path.replace("\\", "/")
        ip_ver_yaml = f'\n      ip-version: "{self.ip_version}"' if self.ip_version and self.ip_version != "dual" else ""
        sandbox_ipv6 = "false" if self.ip_version == "ipv4" else "true"

        listeners_lines: list[str] = []
        groups_lines: list[str] = []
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
        return cfg_file

    async def start(self) -> None:
        if not os.path.isfile(self.profile_path):
            raise FileNotFoundError(f"订阅文件不存在: {self.profile_path}")
        if not os.path.isfile(self.mihomo_bin):
            raise RuntimeError(f"未找到 Mihomo 可执行文件: {self.mihomo_bin}")

        self.iso_dir = tempfile.mkdtemp(prefix="google_ip_batch_")
        if self.clash_dir and os.path.isdir(self.clash_dir):
            for fn in ("geoip.dat", "geosite.dat", "Country.mmdb", "country.mmdb"):
                src = os.path.join(self.clash_dir, fn)
                if os.path.isfile(src):
                    shutil.copy2(src, os.path.join(self.iso_dir, fn))

        safe_dirs = list(
            dict.fromkeys([p for p in (self.clash_dir, os.path.dirname(self.profile_path), self.iso_dir) if p])
        )
        env = os.environ.copy()
        existing_safe = env.get("SAFE_PATHS", "")
        env["SAFE_PATHS"] = os.pathsep.join([d for d in ([existing_safe] + safe_dirs) if d])
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

        self._ctrl_client = httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(10.0))

        last_err = ""
        for _attempt in range(3):
            ports = pick_free_ports(self.workers + 1)
            self.ctrl_port = ports[0]
            self.worker_ports = ports[1:]
            cfg_file = self._write_config(self.iso_dir, self.ctrl_port, self.worker_ports)

            self._proc = subprocess.Popen(
                [self.mihomo_bin, "-d", self.iso_dir, "-f", cfg_file],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                env=env,
                creationflags=creationflags,
            )

            ready = False
            for _ in range(40):
                await asyncio.sleep(0.2)
                if self._proc.poll() is not None:
                    err_bytes = self._proc.stderr.read() if self._proc.stderr else b""
                    last_err = err_bytes.decode("utf-8", errors="ignore").strip()
                    break
                try:
                    resp = await self._ctrl_client.get(f"http://127.0.0.1:{self.ctrl_port}/version", timeout=1.0)
                    if resp.status_code == 200:
                        ready = True
                        break
                except Exception:
                    pass

            if ready:
                return

            self._terminate_proc()
            if "address already in use" not in last_err.lower() and "bind:" not in last_err.lower():
                break

        await self.close()
        detail = f" ({last_err[:200]})" if last_err else ""
        raise RuntimeError(f"隔离 Mihomo 沙盒启动失败，请检查内核版本（需 v1.18+）与订阅格式{detail}")

    async def list_nodes(self, include_regex: str = "", exclude_regex: str = "") -> tuple[list[str], int]:
        assert self._ctrl_client is not None
        resp = await self._ctrl_client.get(f"http://127.0.0.1:{self.ctrl_port}/proxies/WORKER_0", timeout=4.0)
        resp.raise_for_status()
        all_raw_nodes: list[str] = resp.json().get("all", [])

        inc_re = re.compile(include_regex, re.I) if include_regex else None
        exc_re = re.compile(exclude_regex, re.I) if exclude_regex else None

        nodes: list[str] = []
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
        return nodes, skipped_info

    async def fetch_delays(self, timeout_ms: int = 4000) -> dict[str, int]:
        assert self._ctrl_client is not None
        try:
            q_url = urllib.parse.quote("https://cp.cloudflare.com/generate_204", safe="")
            resp = await self._ctrl_client.get(
                f"http://127.0.0.1:{self.ctrl_port}/group/WORKER_0/delay?url={q_url}&timeout={timeout_ms}&expected=204",
                timeout=max(8.0, timeout_ms / 1000.0 + 4.0),
            )
            if resp.status_code == 200:
                data = resp.json()
                return {str(k): int(v) for k, v in data.items() if isinstance(v, (int, float))}
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
        return {}

    async def select_node(self, worker_idx: int, node_name: str) -> None:
        assert self._ctrl_client is not None
        group_name = self.worker_group_name(worker_idx)
        resp = await self._ctrl_client.put(
            f"http://127.0.0.1:{self.ctrl_port}/proxies/{group_name}",
            json={"name": node_name},
            timeout=3.0,
        )
        resp.raise_for_status()

    def _terminate_proc(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2.5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=1.5)
        except Exception:
            pass
        finally:
            if proc.stderr:
                try:
                    proc.stderr.close()
                except Exception:
                    pass

    async def close(self) -> None:
        if self._ctrl_client is not None:
            try:
                await self._ctrl_client.aclose()
            except Exception:
                pass
            self._ctrl_client = None
        self._terminate_proc()
        if self.iso_dir:
            shutil.rmtree(self.iso_dir, ignore_errors=True)
            self.iso_dir = None

    async def __aenter__(self) -> MihomoSandbox:
        await self.start()
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.close()
