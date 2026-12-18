# 谷歌出口归属地检测工具集

零第三方依赖（客户端全部使用内置标准库），用于验证当前出口网络地址在谷歌内部地理数据库中的实际判定位置。

## 目录结构

```text
google-ip-check/
├── run_all.py                     # 一键汇总运行入口（支持单出口与 --clash-all 全节点批量扫描）
├── batch_clash_check.py           # Clash 全节点隔离沙盒并发批量检测引擎（零依赖）
├── method3_no_key_probe.py        # 方案 3：免密钥立即探测（含三级归属库兜底与 OpenAI 门禁）
├── method2_geolocation_api.py     # 方案 2：谷歌地图地理定位官方接口
├── reports/                       # 运行后自动导出的批量体检报告（已加入 .gitignore）
└── method1_appengine/             # 方案 1：谷歌应用引擎自建回显服务
    ├── main.py                    # 服务端代码（可部署上云，也可本地模拟运行）
    ├── app.yaml                   # 应用引擎配置文件
    ├── requirements.txt           # 云端启动依赖
    └── client.py                  # 客户端调用脚本
```

## 快速开始

### 1. 立即验证（方案 3：免密钥、零配置，已整合多项目精华）

并发探测谷歌全系 7 条业务线、跨大厂地理基准与出口风险属性，并自动生成综合体检与历史变动结论：
- **出口档案与属性对照**：常规参考出口 vs 谷歌实际所见出口（自动识别 `IPv6` 与多出口轮换池），同步标出机房托管 / 代理出口 / 移动网络属性
- **谷歌全系判定**：
  - 谷歌账号登录系统（`accounts.google.com` 隐藏 `region` 字段）
  - 谷歌服务条款国家版本（`policies.google.com/terms`）
  - 谷歌应用商店地区（`play.google.com`）
  - 谷歌大模型地区与可用性（`gemini.google.com`）
  - 影音服务轻量接口与会员可用性（`youtube.com/sw.js_data` + `youtubei/v1/browse` + `google.cn` 送中标记）
  - 视频边缘机房节点（`redirector.googlevideo.com/report_mapping`）
  - 谷歌搜索首页地区与人机验证检测（`google.com` + `/search`）
  - 谷歌地图初始中心坐标（`google.com/maps`）
- **跨大厂独立基准**：苹果全球国家探针、边缘网络追踪（国家 + 机房 + 出口）、商业合规地理库（国家 + 省/州）
- **历史变动对比**：自动记录 `.last_state.json`，下次运行自动提示出口或谷歌归属是否发生漂移（加 `--no-state` 可关闭）

在项目目录下打开终端直接运行：

```powershell
git clone https://github.com/denghuishenmi/google-ip-check.git
cd google-ip-check
python run_all.py
```

如需以结构化数据格式输出（方便二次处理或保存日志）：

```powershell
python run_all.py --json
```

如果本机通过代理访问谷歌，且脚本未自动命中系统代理，可以手动指定代理地址：

```powershell
python method3_no_key_probe.py --proxy http://127.0.0.1:7890
```

### 1.5 一键并发批量检测 Clash 全部节点（不打断当前上网）

自动识别本机 `Clash Verge Rev` 当前激活的订阅与内核，在临时隔离沙盒中开启多路并发回环端口逐一审计全部真实节点（谷歌登录、服务条款、`Gemini`、影音地区、`Cloudflare` 与 `OpenAI` 门禁），并在 `reports/` 下自动生成可读报告与可直接复制的白名单正则：

```powershell
# 默认 8 路并发扫描当前激活订阅的全部真实节点
python run_all.py --clash-all

# 或直接运行批量引擎，按正则筛选或排除指定节点
python batch_clash_check.py --include "美国|新加坡|日本" --exclude "免费|下载专用"

# 手动指定任意 Clash 订阅文件，仅终端显示不写文件
python batch_clash_check.py --profile "C:\path\to\sub.yaml" --no-export
```

评级含义说明：
- **全线真纯净**：谷歌登录系统、服务条款、大模型与影音地区完全一致且均非受限区，同时通过 `OpenAI` 门禁；
- **已送中(`CN`)**：谷歌登录、服务条款、大模型或影音任一项被判为中国大陆（即使其他业务线正常也会明确标出）；
- **地区/AI受限**：节点归属为受限地区（如正常 `HK`/`IR`）或未通过 `Gemini`/`OpenAI` 门禁。

### 2. 方案 2：谷歌地图地理定位官方接口（精确到经纬度）

准备步骤：
1. 登录谷歌云控制台（`https://console.cloud.google.com/`），新建或选择一个项目，并绑定结算账号（谷歌地图平台每月提供免费额度）。
2. 在左侧菜单“接口与服务 → 库”中搜索 `Geolocation API` 并点击启用。
3. 在“接口与服务 → 凭据”中点击“创建凭据 → 密钥”，复制生成的密钥（建议在密钥限制里仅勾选 `Geolocation API`）。

拿到密钥后运行：

```powershell
python method2_geolocation_api.py --key 你的密钥
```

或者通过环境变量传入：

```powershell
$env:GOOGLE_MAPS_API_KEY="你的密钥"
python run_all.py
```

### 3. 方案 1：谷歌应用引擎自建回显服务（最贴近底层数据库）

**第一步：本地联调测试（可选，确认代码可正常运行）：**

打开第一个终端启动本地模拟服务：

```powershell
python method1_appengine/main.py
```

打开第二个终端请求本地服务验证链路：

```powershell
python method1_appengine/client.py --url http://127.0.0.1:8080
```

**第二步：部署到谷歌云（免费额度可用）：**

1. 在谷歌云控制台创建项目并绑定结算账号（`F1` 实例在标准环境免费额度内，自用检测基本不产生费用）。
2. 安装谷歌云命令行工具（`Google Cloud CLI`），在终端执行登录与绑定项目：
   ```powershell
   gcloud auth login
   gcloud config set project 你的谷歌云项目编号
   ```
3. 首次使用应用引擎需初始化区域（选离你较近的区域，如 `asia-northeast1` 东京或 `us-central`）：
   ```powershell
   gcloud app create --region=asia-northeast1
   ```
4. 进入 `method1_appengine` 目录部署：
   ```powershell
   cd method1_appengine
   gcloud app deploy
   ```
5. 部署完成后命令行会输出访问地址（形如 `https://你的项目编号.an.r.appspot.com`），用客户端脚本验证当前出口：
   ```powershell
   python method1_appengine/client.py --url https://你的项目编号.an.r.appspot.com
   ```
   也可以传给一键脚本同时对比方案 1 和方案 3：
   ```powershell
   python run_all.py --appengine-url https://你的项目编号.an.r.appspot.com
   ```
