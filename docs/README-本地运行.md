# 山海夜行 · 终极单机版运行说明（官方 H5 客户端 + `mockserver` 统一服务）

本目录把**官方 H5 客户端**完整镜像到本地，提供统一的**全功能单机版**（运行于 `127.0.0.1:8810` / `8811`），支持本地电脑一键游玩及 Cloudflare 隧道外网手机游玩。

## 一、怎么跑

- **本地全功能单机版**：双击 [一键启动_全功能版.bat](file:///E:/com/山海经/一键启动_全功能版.bat)
  - 清理旧端口并启动 `mockserver/mock_center.py`（HTTP `127.0.0.1:8810`）与 `mockserver/mock_ws.py`（WS `127.0.0.1:8811`）
  - 服务就绪后自动打开浏览器访问：`http://127.0.0.1:8810/index_nav.html?yyplat=junhai&appFlag=1&uid=shjtest&autofight=0`
  - 停止服务请双击 [一键停止_全功能版.bat](file:///E:/com/山海经/一键停止_全功能版.bat)
- **外网手机版**：双击 [一键启动_外网手机版.bat](file:///E:/com/山海经/一键启动_外网手机版.bat)（通过 `tools/cloudflared.exe` 建立公网 HTTPS/WSS 隧道并输出局域网与公网地址）；停止请双击 [一键停止_外网手机版.bat](file:///E:/com/山海经/一键停止_外网手机版.bat)。

约 20–30 秒后自动进入**主城**（默认角色为 **Lv.60 本地道君（V3）**，存档持久化于 [save_shjtest.json](file:///E:/com/山海经/mockserver/save_shjtest.json)）。如想直接进入自动战斗回放，把浏览器地址参数改为 `&autofight=1` 即可。

> 必须走 http（Egret 用 XHR 拉 res.json，file:// 会被 CORS 拦），用 `.bat` 起服务，别双击 html。

## 二、终极单机版核心特性

| 能力 | 说明 |
|---|---|
| 全协议覆盖 + 万能兜底 | `1,040` 个已注册业务 handler（100% 覆盖官方 `1,029` 条 `1xxxx` 协议 + `20101~20104` 阵法 / `20601~20603` 神魔道 / `20901~20902` 山海助手），未覆盖冷门 `2xxxx` 协议自动由 `proto_schema.build_default_response` 兜底，且出包强制非空防解码异常 |
| 官方表驱动公式与战斗引擎 | `formula_engine.py` + `battle_engine.py` 接入 `config.data` 128 张真实表与 45 项系数，支持 Buff/DoT 叠层、护盾、反击、控免、亡语、闪避、重伤抗疗、开局光环与神器开场技 |
| 免付费模拟充值 / VIP / 特权卡 | 拦截 `YUSDK.pay` 与 `SdkUtils.pay` 直连 `11002`（首充翻倍、VIP 经验升级、特权卡同步激活并实时推包刷新界面） |
| 前端 UI 修复与分场景 BGM | 整合山海之路防花屏、图鉴 69 卡面秒出、仙兽阁倒计时、历练/神魔道/跨服解锁、404 真实素材兜底与分场景 BGM/音效差异化兜底 |
| `client/` 只读缓存隔离 | 回源缓存统一写入 `mockserver/httpres_cache/` 并启用静态资源缓存（`max-age=3600`），不污染 `client/` 原始镜像 |

## 三、核心目录

```text
E:\com\山海经\
├── 一键启动_全功能版.bat         启动全功能单机版 (8810/8811) + 自动打开浏览器
├── 一键停止_全功能版.bat         停止 8810/8811 服务进程
├── 一键启动_外网手机版.bat       启动全功能版 + Cloudflare 公网隧道（手机外网游玩）
├── 一键停止_外网手机版.bat       停止 cloudflared 与 8810/8811 服务进程
├── client\                      官方 H5 客户端镜像（只读）
├── tools\                       cloudflared.exe（外网手机版隧道工具）
├── docs\                        官方单机版说明与验收文档
└── mockserver\                  全功能单机版服务端（HTTP 8810 / WS 8811）
    ├── mock_center.py           HTTP 中台 + 隔离缓存 + 前端补丁 + 404 兜底 + /battle/fight.json
    ├── mock_ws.py               WS 网关 + 业务 handler + Schema 自动兜底 + 非空包填充
    ├── formula_engine.py        官方公式引擎
    ├── battle_engine.py         全机制回合制战斗演算器
    ├── player_state.py          线程安全 JSON 存档管理
    ├── proto_schema.py          动态 Protobuf 编解码 + 默认响应生成
    ├── handlers\                全子系统业务处理器（10 模块）
    ├── httpres_cache\           缺失 CDN 资源隔离缓存目录
    ├── save_shjtest.json        默认本地玩家存档
    └── ws.log                   实时协议日志
```
