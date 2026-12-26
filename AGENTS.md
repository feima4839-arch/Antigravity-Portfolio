# 电子礼物仓库每日工作规范（AGENTS.md）

本仓库（`Antigravity-Portfolio`）用于存放每日制作的离线单文件电子礼物。每次开始制作新礼物前，请先阅读本文件并严格按以下固定流程执行。

---

## 一、核心规则

### 1. 每日产出数量
每天制作 **1–3 个** 电子礼物，数量根据当天额度消耗情况决定：
- **额度紧张**：仅制作 **1 个轻量礼物**（`quota_tier: "light"`）。
- **额度充足**：制作 **1 个主礼物**（`quota_tier: "medium"` 或 `"heavy"`）+ **最多 2 个小礼物**（`quota_tier: "light"`）。

### 2. 类型轮换与主题方向
- **类型不限，必须轮换**：开工前先查看 `gifts/index.json` 中最近的记录，**不要连续重复同一类别**。可选类型包括但不限于：
  - 小游戏、互动贺卡、生成艺术、SVG 插画、粒子/烟花模拟、音乐可视化、小工具（番茄钟/抽奖/倒计时等）、互动故事、数据可视化、动态壁纸页，也可以自由拓展新形式。
- **主题参考**：优先结合 **武夷岩茶**、**节气节日**、**宿舍生活**，鼓励自由发挥与跨界融合，不必局限于上述主题。

### 3. 单个礼物产出规格
每个礼物目录必须包含以下两个文件：
1. **`gift.html`**：完全自包含的单文件 HTML（所有 CSS 与 JavaScript 均内嵌在文件内）。
2. **`meta.json`**：描述文件，使用 UTF-8 编码的 JSON 对象，包含以下 **5 个必需字段**：
   - `title`：礼物标题（字符串）
   - `date`：创建日期，格式 `YYYY-MM-DD`
   - `category`：礼物类别（如 `"小游戏"`、`"生成艺术"`、`"小工具"` 等）
   - `description`：一句话介绍（字符串）
   - `quota_tier`：额度档位，仅限 `"light"` / `"medium"` / `"heavy"`

`meta.json` 示例：
```json
{
  "title": "冬夜宿舍·岩茶工夫泡",
  "date": "2026-12-26",
  "category": "小游戏",
  "description": "在冬至寒夜的宿舍茶席上，选茶控温、环壁高冲、坐杯出汤，体验七泡有余香的武夷岩茶工夫泡。",
  "quota_tier": "heavy"
}
```

### 4. 目录结构
所有礼物统一存放在 `gifts/` 目录下，目录命名格式为 `YYYY-MM-DD-<英文短名>`（英文短名使用小写字母、数字与连字符 `kebab-case`）：

```text
Antigravity-Portfolio/
├── AGENTS.md
└── gifts/
    ├── index.json
    └── YYYY-MM-DD-<英文短名>/
        ├── gift.html
        └── meta.json
```

### 5. 维护索引文件 `gifts/index.json`
- `gifts/index.json` 为 JSON **数组**。
- 每新增一个礼物，将该礼物 `meta.json` 的全部 5 个字段加上 `path` 字段（形如 `gifts/YYYY-MM-DD-<英文短名>/gift.html`），**追加**到数组末尾。
- **严禁删除、清空或篡改旧礼物的目录与索引记录。**

`gifts/index.json` 示例：
```json
[
  {
    "title": "冬夜宿舍·岩茶工夫泡",
    "date": "2026-12-26",
    "category": "小游戏",
    "description": "在冬至寒夜的宿舍茶席上，选茶控温、环壁高冲、坐杯出汤，体验七泡有余香的武夷岩茶工夫泡。",
    "quota_tier": "heavy",
    "path": "gifts/2026-12-26-wuyi-gongfu-tea/gift.html"
  }
]
```

### 6. 安全、隐私与兼容性要求
每个 `gift.html` 必须同时满足：
- **零外部引用**：不引用任何外部脚本、外部样式表、外部字体（含 CDN / Google Fonts）、外部图片或音视频链接；请使用系统字体栈及内嵌 SVG / Canvas / Web Audio。
- **零网络请求**：禁止使用 `fetch`、`XMLHttpRequest`、`WebSocket`、`EventSource`、`sendBeacon` 等任何联网 API。
- **零数据收集**：不植入追踪统计代码，不收集或上报用户信息，避免不必要的浏览器存储读写（如 `localStorage`、`sessionStorage`、`document.cookie`）。
- **零外部跳转**：不放置指向外部网站的链接，禁止 `window.open` 跳转外部网址。
- **体积上限**：单个 `gift.html` 文件大小严格控制在 **500KB（512,000 字节）以内**。
- **双端兼容**：电脑端（鼠标/键盘）与手机端（触控/窄屏，如 `390px` 宽）均能正常打开、无横向溢出、操作流畅。

### 7. 提交与推送
每次完成当天的全部礼物与索引更新后，统一提交并推送至 GitHub 仓库的 `main` 分支，确保仓库工作区干净、无临时文件残留。
- **推送前强校验**：**每次执行 `git push` 前，必须校验 `gifts/index.json` 中每一个条目的 `path` 对应的文件在磁盘上真实存在**；如发现拼写错误或文件缺失，严禁推送，须修正并重新校验通过后再推送。

---

## 二、每日固定执行清单

1. **查看现状与查重**：检查 `git status`，读取 `gifts/index.json`，确认当天日期（`YYYY-MM-DD`）与上一礼物的 `category`，决定今天制作的数量（1–3 个）、`quota_tier` 与不重复的类别和主题。
2. **创建目录与文件**：新建 `gifts/YYYY-MM-DD-<英文短名>/`，编写自包含的 `gift.html` 与规范的 `meta.json`。
3. **追加索引**：将带 `path` 字段的元数据追加到 `gifts/index.json` 末尾（保留全部历史条目）。
4. **静态与安全自检**：
   - 校验 `meta.json` 与 `gifts/index.json` 为合法 JSON 且字段完整，并核验 `gifts/index.json` 中**全部条目**（不仅限于当天新增）的 `path` 对应文件真实存在。
   - 确认 `gift.html` 体积 `< 512000` 字节。
   - 扫描确认不含 `http://`、`https://`、外部标签引用、网络请求、存储采集或外链跳转关键字。
5. **浏览器实测验收**：在桌面端（如 `1280×800`）与移动端（如 `390×844`）视口下打开 `gift.html`，确认无控制台报错、无外部请求、无横向滚动溢出，且核心交互可完整体验。
6. **校验并提交推送**：
   推送前先运行以下命令校验 `gifts/index.json` 中所有 `path` 对应的文件真实存在（任一缺失会直接报错中断）：
   ```bash
   python3 -c 'import json, os, sys; items = json.load(open("gifts/index.json", encoding="utf-8")); missing = [x.get("path") for x in items if not x.get("path") or not os.path.isfile(x["path"])]; sys.exit(f"Missing paths: {missing}") if missing else print(f"OK: verified {len(items)} gift path(s) in gifts/index.json")'
   git add AGENTS.md gifts/index.json gifts/YYYY-MM-DD-<英文短名>/meta.json gifts/YYYY-MM-DD-<英文短名>/gift.html
   git commit -m "feat(gift): YYYY-MM-DD <英文短名> (<礼物标题>)"
   git push origin main
   ```
   （首次推送空仓库时使用 `git push -u origin main`。）
