# google-ip-check · 谷歌出口归属地与 Clash 纯净度审计控制台

集 **现代 Web 控制台**（`FastAPI + React + TypeScript + Tailwind CSS + TanStack Table`）与 **Rich 增强型 CLI** 于一体的双轨检测工具，用于审计当前出口或 Clash 全部节点在谷歌全系与 OpenAI 中的实际归属判定、送中情况与共享落地出口。

- **普通用户免 Node.js 开箱即用**：前端已预打包至服务静态目录（或通过 Release 分发），安装 Python 包即可启动本地安全控制台。
- **双轨体验**：高频 **Clash 全节点批量体检** 推荐使用 Web 控制台；无桌面 Linux SSH 与自动化脚本继续使用 `gip` Rich CLI 或 `--json` 管道。

## 核心亮点

- **全闭环 Web 控制台（默认仅绑定 `127.0.0.1`）**
  - **批量体检台**：SSE 实时流式刷新、秒级取消、超时/失败节点一键增量重测、KPI 联动筛选、多列排序、节点详情抽屉（完整保留每项探针 `raw` 与耗时）。
  - **共享谷歌出口聚类**：自动聚合同 IP 落地簇，识别机场按区域集中送中，支持一键去重优选（每共享出口仅保留最低延迟纯净节点）。
  - **白名单 & `Script.js` 工作台**：交互式勾选生成 RE2 正则与锚点片段；支持指定本机 `Script.js` → **Unified Diff 预览 → 自动备份至 `data/backups/` → 原子写回与一键回滚**。
  - **单出口 15 项深度体检**：并发点亮谷歌全系与跨大厂基准、双栈/轮换预警、离线坐标卡片（不加载第三方地图瓦片防泄密）；支持从批量表直接点选某个节点在临时单端口沙盒深检（不打断当前上网）。
  - **历史批次与漂移对比**：本地 SQLite 记录每次扫描，醒目标出 `纯净 → 送中(CN)` 回归告警，支持导出 **静态 HTML / Markdown / JSON**（均支持一键脱敏）。
  - **安全与隐私**：`Host`/`Origin` 校验（防 DNS Rebinding / CSRF）、一次性启动令牌兑换 `HttpOnly; SameSite=Strict` Cookie、React/HTML 全转义防 XSS、全局一键脱敏模式。
- **高性能去重引擎**：消除旧版重复探针与 Windows `curl.exe` 并发进程风暴，改用 `httpx` 按节点连接池复用、`PyYAML` 安全解析订阅（绝不暴露订阅 URL/Token），统一 `play`/`home` CN 红线与非阻塞提示规则。

## 快速开始

### 1. 安装（推荐虚拟环境）

```powershell
git clone https://github.com/denghuishenmi/google-ip-check.git
cd google-ip-check
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
```

### 2. 启动 Web 控制台（推荐）

```powershell
gip web
```

终端会打印带一次性随机令牌的本地链接并自动打开浏览器（令牌验证后立即写入 `HttpOnly` Cookie 并从地址栏抹除）。

### 3. 命令行兜底（Rich CLI & `--json`）

```powershell
# 批量并发体检 Clash 全部节点（补齐商店地区与共享出口聚类表格）
gip batch
gip batch --include "美国|新加坡|日本" --exclude "免费|下载专用" --workers 8
gip batch --json

# 单出口 15 项深度体检（可选方案 1 / 方案 2）
gip probe
gip probe --proxy http://127.0.0.1:7890 --json

# 对比最近两次历史扫描漂移
gip diff

# 从历史记录导出脱敏静态 HTML 报告
gip export latest --format html --masked
```

旧脚本入口依然保留兼容：`python run_all.py`、`python run_all.py --clash-all`、`python run_all.py --web`、`python batch_clash_check.py`、`python method3_no_key_probe.py`。

## 前端开发（仅修改 UI 时需要 Node.js 20+）

```powershell
cd web
npm ci
npm run dev       # 本地热更新（自动代理 /api 到 127.0.0.1:18765）
npm run build     # 类型检查并打包输出到 src/google_ip_check/server/static/
```

## 目录结构

```text
google-ip-check/
├── pyproject.toml                   # Python 包配置与 gip CLI 入口
├── src/google_ip_check/
│   ├── models.py                    # Pydantic v2 统一数据结构（OpenAPI 源头）
│   ├── privacy.py                   # 确定性脱敏掩码器
│   ├── probes/                      # 去重异步 httpx 探针与纯函数解析器
│   ├── clash/                       # PyYAML 订阅发现、Mihomo 沙盒、Script.js Diff/备份写回
│   ├── engine/                      # 统一评级口径、共享出口聚类、事件调度与跨批次 Diff
│   ├── storage/                     # SQLite 历史库与 HTML/MD/JSON 导出器
│   ├── server/                      # FastAPI 安全服务端与静态前端产物
│   └── cli/                         # Rich 增强型 CLI
├── web/                             # React + TypeScript + Vite + Tailwind + TanStack Table
├── tests/                           # pytest 离线单测与 API 安全集成测试
├── method1_appengine/               # 方案 1：谷歌应用引擎云端回显服务
└── run_all.py / batch_clash_check.py / method3_no_key_probe.py  # 旧入口兼容壳
```

## 远期路线图（Phase 3）

当前 Phase 1 保持前后端 OpenAPI 解耦与移动端响应式布局，后续规划评估基于 **Tauri 2 / Capacitor** 复用同一套 `web/` 前端打包安卓 APK（支持轻量单出口探测或远程连接 PC/NAS 控制台）。

## 许可证

MIT
