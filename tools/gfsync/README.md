# 官服新版图鉴数据 · 抓取与核验（2026-12-18）

> 可读成果：[山海经异兽录 · 六周年官服新版全种族图鉴](../../docs/山海经异兽录_六周年官服全种族图鉴.md)（186 条，由 [build_codex_md.py](build_codex_md.py) 生成）。

**结论：能从当前官服公开端点拿到新版配置、资源映射和真正的角色素材，不用你自己去抓包。** 公开入口的 H5 首页仍是 2020 版；但区服元数据仍由线上接口返回，按它给出的**配置版本、资源版本和客户端版本**换用真实地址就能下载。原有 2020 镜像和模拟器未覆盖。

## 1. 接口链路

1. 区服元数据（公开、不登录）：[官服接口](https://apishj.shxyou.com/api/Plat/getIpPort/platform_identify/junhai/channel_identify/1000/version_code/1.0/server_index/1)。响应头中的版本由接口分配，实际元数据是响应体 `data`。
   - 客户端 `client_version_code`: `27.0.0.265060_11161552`
   - 配置 `config_version_code`: `27.0.0.261853_12071837`
   - 资源 `resource_version_code`: `20.2.0_240283_202503031800`
2. 配置直链：[config.data](https://shjht01.shxyou.com/h5/client_config/27.0.0.261853_12071837/config.data)、[nameConfig.json](https://shjht01.shxyou.com/h5/client_config/27.0.0.261853_12071837/nameConfig.json)。
3. 资源配置表：[map_20.2.0_240283_202503031800.json](https://shjht01.shxyou.com/h5/res_map/map_20.2.0_240283_202503031800.json)。
4. 资源映射把“逻辑路径”转为 MD5 文件名；真实文件为 `https://shjht01.shxyou.com/h5/res/<md5文件>`。不是直接拼 `/card_v37/...` 到 `h5/res/`。
5. [下载脚本](fetch_official.py) 会重新查区服元数据、下载 5 份来源文件与 8 份样例，并写来源摘要；`--verify-only` 离线检查来源摘要、ZIP CRC、样例 PNG/JPEG 魔数和映射绑定。[抓取摘要](official_2026/manifest.json) 可作为历史留档，未来线上版本更新后，重新抓取不要直接覆盖这份记录。

## 2. 数据对账

| 项目 | 已有 2020 冻结镜像 | 当前官服新版配置 |
|---|---:|---:|
| 配置表 | 128 | 491 |
| `partnerConfig` 行数 | 598 | 2,201 |
| `partnerSkinConfig` 行数 | 239 | 286 |
| 新版资源映射条目 | — | 66,534（55,726 个不同 MD5 目标） |

“伙伴行”不等于图鉴显示位或独立角色：例如同一异兽的升星/升阶形态另有行，`show` 与 `plate` 也有类型差别。**保留 2020 的组内 ID 不能当作已补齐 2026 内容。**

[核查清单](official_2026/capture_audit.json) 中，当前新版 `partnerConfig` 按 `camp` 行数：九天（1）370、四海（2）280、八荒（3）371、神道（4）538、混沌（5）484、创世（6）152、未映射（99）6。camp 中文名来自 `basicsTextConfig.config.text_2`。这份原始配置是完整抓到后的分类基础，不表示客户端已接通这些分类。`show` 不是阵营编号：`camp=4` 神道里有 `show=103` 的条目，创世有 `show=105`；新进化形态还带无 `plate` 和特殊 `show` 值，不能一概映射到旧图鉴。

代表性条目：
- 黄帝 `12044605`：配置 `camp=4`（神道），`show=103`，`quality=5`，`plate=6`。
- 伏羲 `12060105`、女娲 `12060205`、盘古 `12060305`：配置 `camp=6`（创世），`show=105`，`quality=5`，`plate=6`。
- 女娲的默认皮肤 `6020501`；盘古 `6030501`；三者的化圣/神谕皮肤另配置。应当优先查全量配置，不要用 2020 表上同数字的空位。
- 对 `partnerConfig` 名称查了 `健次郎`、`北斗`、`拳四郎`：没有查到，不能据此断言联名绝对不存在；应在部署前再检查活动/皮肤和其它命名表。

## 3. 已从官方下载并目视核验的样例

[样例目录](official_2026/verified_samples) 内有以下 8 张官方原图（4 张实际卡面、4 张对应异兽立绘）；[清单](official_2026/manifest.json) 记录每张的直链与 MD5 绑定。可以看到各自不同的角色画风、卡框与卡面，而不是拿朱雀/帝江顶包。

| 角色 | 卡面（PNG） | 立绘（JPEG） | 映射动作资源 |
|---|---|---|---|
| 伏羲 | [卡面](official_2026/verified_samples/伏羲_12060105_卡面.png) | [立绘](official_2026/verified_samples/伏羲_12060105_立绘.jpg) | `/action2/12060105/…` |
| 女娲 | [卡面](official_2026/verified_samples/女娲_12060205_卡面.png) | [立绘](official_2026/verified_samples/女娲_12060205_立绘.jpg) | `/action2/12060205/…` |
| 盘古 | [卡面](official_2026/verified_samples/盘古_12060305_卡面.png) | [立绘](official_2026/verified_samples/盘古_12060305_立绘.jpg) | `/action2/12060305_v1/…` |
| 黄帝 | [卡面](official_2026/verified_samples/黄帝_12044605_卡面.png) | [立绘](official_2026/verified_samples/黄帝_12044605_立绘.jpg) | `/action2/12044605/…` |

**全图鉴状态与边界（2026-12-18 12:58 更新）**：已全量下载新版配置（491 表，已抽出 `official_2026/config_tables/*.json`）、资源映射（66,534 条）和 **55,726 个唯一资源文件（3,323,013,624 B，3.32 GB，逐文件 MD5 校验 0 失败）**。见 [最新度对账](../../docs/官服新版数据_最新度对账.md) 与 `official_2026/resource_sync.json`。尚未覆盖 `client/`、未替换客户端读取逻辑、尚未验证登录后图鉴显示、抽卡、上阵及战斗。

## 4. 复现（只读校验）

在本项目根运行（`python` 按本机实际发行版路径调用）：

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -X utf8 tools\gfsync\fetch_official.py --verify-only
```

已用该命令复核线上版本与历史抓取一致，记录在 [当前线上元数据](official_2026/current_server_response.json)。后续也可仅检查线上版本、不覆盖历史抓取：

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -X utf8 tools\gfsync\fetch_official.py --refresh-metadata
```

8 份样例均已通过文件头检查与官方逻辑路径 → MD5 → 文件内容核对；5 份来源文件 SHA-256 与清理后的校验件一致，ZIP 35 个条目 CRC 全部通过。

## 5. 全量资源与最新度对账

- `sync_resources.py --workers 24`：按 `resmap.json` 的 55,726 个唯一 MD5 文件名全量下载到 `official_2026/h5/res/`，可断点续跑；结果在 `official_2026/resource_sync.json`（complete=true，0 失败，3,323,013,624 B；每个文件的内容 MD5 与文件名一致）。
- `extract_config_tables.py`：把 `config.data` 的 491 张表解到 `official_2026/config_tables/`。
- `official_2026/stale_audit.json` + [最新度对账](../../docs/官服新版数据_最新度对账.md)：列出仍为旧版的块（config 128→491 表、nameConfig、资源映射、client main 4 行差异）和官方已一致的静态 JS。
- 另存：`official_2026/client_thm.min.js`（与本地 theme 字节一致）、`official_2026/api/plat_listPlat_1.0.json`（1,233 个区服）。

