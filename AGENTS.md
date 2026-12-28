# 电子礼物仓库每日工作规范（AGENTS.md）

本仓库（`Antigravity-Portfolio`）用于存放每日制作的离线单文件电子礼物。每次开始制作新礼物前，请先阅读本文件并严格按以下固定流程执行。

---

## 一、核心规则

### 1. 每日调度与产出数量
- **每日定时任务默认策略（每晚 23:30 北京时间 `Asia/Shanghai`）**：
  由于云端定时任务运行环境无法自动读取账号的 5 小时 / 周额度百分比，定时任务采用**固定策略**——每天稳定制作 **1 个电子礼物**（优先使用高思考强度模型档位如 `pro` 进行深度构思与精细打磨；仅在额度偏紧时降档为 `flash`）；若当天日期（按北京时间 `YYYY-MM-DD` 计算）在 `gifts/index.json` 中已有礼物记录，则按跳过处理，避免重复制作。
- **可确认额度时的额度门禁规则（手动触发或环境支持额度查询时适用）**：
  1. **平时**：只有当 5 小时额度剩余 **> 25%** 时才制作 **1 个**；5 小时额度剩余 **≤ 25%** 时，今天跳过。
  2. **特殊情况**：只有在**周额度刷新的前一天**、且周额度剩余 **> 10%** 时，才允许一次制作 **3 个**（1 个主礼物 + 2 个小礼物）；这一天如果周额度剩余 **≤ 10%**，按平时规则处理。
  3. **无法确认额度**：如果某次任务明确要求执行额度检查但无法确认当前额度，按额度不足处理，今天跳过，不要猜测执行。
- **跳过制作日的处理规范**：遇到需要跳过制作的日子，**完全跳过**——不制作礼物、不创建或写入 `gift-log.md`、不提交、不推送，**但仍须按第 8 节规范向飞书群「电子礼物」发送跳过通知并写明跳过原因**。

### 2. 类型轮换、风格自由与精品电子产品标准
- **最近 3 天不重复同类**：开工前先查看 `gifts/index.json`，检查**最近 3 天**（近 3 个自然日内的全部条目）的 `category`，**新礼物的 `category` 不得与最近 3 天的任何礼物重复**。
- **不拘束于小游戏，打造精美的电子产品**：可选类型包括但不限于拟物电子器物（机械表/调音台/示波器/胶片相机/天文星盘）、实用桌面与移动小工具（番茄钟/抽奖/倒计时/节拍器/单位换算器）、数据与科学可视化仪、交互艺术品、SVG 插画/版画、生成艺术、粒子/烟花模拟、声学/音乐合成器、互动叙事/画廊、动态壁纸页，鼓励自由拓展新类别。
- **视觉风格自由切换**：不拘泥于固定模板或单一暗色套路，每次主动更换差异化美学体系（如瑞士国际排版、包豪斯几何、拟物硬件仪表、暖调胶片暗房、博物志手绘/版画、极简展览馆、复古像素终端、纸艺光影等），注重信息层次、排版呼吸感与克制细腻的微动效。
- **往期礼物迭代升级与手机端精调**：允许挑选往期礼物进行版本迭代（重点优化手机端单手触控体验、升级交互深度与视觉/声学质感，做成更精美的电子产品）。迭代时严守「不删除、不篡改旧目录与旧索引记录」红线，须新建独立版本目录（如 `gifts/YYYY-MM-DD-<原短名>-v2/`）追加至 `gifts/index.json` 末尾，并在标题或 `description` 中注明基于哪件作品迭代升级（且遵守近 3 天不重复同类要求：若对近 3 天内的作品迭代，需跨类别重构或满 3 天后再做同类别迭代）。
- **主题方向（开放性思考）**：**完全开放选题，不预设也不局限于特定主题**。可以自由发散、跨界融合，探索自然生态、宇宙天文、物理声学、复古科技、几何美学、日常诗意、历史人文、脑洞交互等任意令人惊喜的方向；此前曾提及的灵感元素（如武夷岩茶、福州、节气节日、英语学习、宿舍生活等）仅作偶尔可选点缀，不再作为优先或默认主题。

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

### 6. 安全、隐私与双端交互规范
每个 `gift.html` 必须同时满足：
- **零外部引用**：不引用任何外部脚本、外部样式表、外部字体（含 CDN / Google Fonts）、外部图片或音视频链接；统一使用系统字体栈及内嵌 SVG / Canvas / Web Audio。
- **零网络请求**：禁止使用 `fetch`、`XMLHttpRequest`、`WebSocket`、`EventSource`、`sendBeacon` 等任何联网 API。
- **零数据收集与本地存储**：不植入追踪统计代码，不收集或上报用户信息，**严禁使用 `localStorage`、`sessionStorage`、`document.cookie`、`indexedDB`**。
- **零外部跳转**：不放置指向外部网站的链接，禁止 `window.open` 跳转外部网址。
- **体积上限**：单个 `gift.html` 文件大小严格控制在 **500KB（512,000 字节）以内**。
- **双端兼容与首屏可见**：电脑端（鼠标/键盘）与手机端（触控/窄屏，如 `390×844`）均能正常打开、无横向滚动溢出；**主要操作按钮必须在桌面端与手机端首屏直接可见，不得要求用户向下滚动才能找到核心按钮**。
- **产品级手感与手机端深度打磨**：合理设计触控热区（≥ 44×44px）、安全区与窄屏自适应布局，配合流畅微动效与可选静音的细腻 Web Audio 交互反馈，确保单文件具备独立电子产品的完成度与把玩质感。
- **长按防系统菜单打断**：涉及长按 / 按住交互的控件，必须同时设置 `touch-action: none`、`user-select: none`、`-webkit-user-select: none`、`-webkit-touch-callout: none`，并拦截 `contextmenu` 事件（`preventDefault()`），防止手机长按触发系统右键菜单或选中文字打断操作。

### 7. 提交与推送
每次完成当天的全部礼物与索引更新后，统一提交并推送至 GitHub 仓库的 `main` 分支，确保仓库工作区干净、无临时文件残留。
- **推送前强校验**：**每次执行 `git push` 前，必须校验 `gifts/index.json` 中每一个条目的 `path` 对应的文件在磁盘上真实存在**；如发现拼写错误或文件缺失，严禁推送，须修正并重新校验通过后再推送。

### 8. 飞书群结果通知与凭证安全规范
- **全结果必通知**：每天 23:30 定时任务（以及飞书 `@机器人 做礼物` 手动触发任务）结束后，无论**做完礼物并推送**、**查重或额度不足跳过**、还是**执行失败**，都必须运行本机脚本向飞书群「电子礼物」发送一条结果通知，写清日期、结果（礼物标题和类型 / 跳过原因 / 失败原因）：
  - **制作并推送成功**：
    ```powershell
    C:\Users\86183\.config\feishu-gift-bot\.venv\Scripts\python.exe D:\feishu\scripts\feishu_notify.py --status success --date YYYY-MM-DD --title "<礼物标题>" --category "<礼物类别>"
    ```
  - **今日跳过**：
    ```powershell
    C:\Users\86183\.config\feishu-gift-bot\.venv\Scripts\python.exe D:\feishu\scripts\feishu_notify.py --status skipped --date YYYY-MM-DD --reason "<跳过原因>"
    ```
  - **执行失败**：
    ```powershell
    C:\Users\86183\.config\feishu-gift-bot\.venv\Scripts\python.exe D:\feishu\scripts\feishu_notify.py --status failed --date YYYY-MM-DD --reason "<失败原因>"
    ```
  （如果是手动触发或 `@机器人 做礼物` 触发，可追加 `--source manual`。）
- **通用派活与安全确认**：群主在飞书群 `@反重力礼物员` 下达的任意任务指令，均需遵守本仓库安全规范；涉及删除文件、付款、发送消息给第三方、修改系统设置等高风险操作时，须先通过 `feishu_notify.py --wait-confirm` 等待群主回复「确认」后方可执行，结束后通过 `--task-report` 汇报成品路径、链接及截图（管理命令见 `scripts/README_FEISHU.md`）。
- **凭证安全红线**：飞书应用的 `App ID`、`App Secret` 等敏感凭证**只能保存在仓库外**的本机配置（`C:\Users\86183\.config\feishu-gift-bot\config.json`）或环境变量中，**严禁写入本仓库任何文件或提交至 GitHub**。

---

## 二、每日固定执行清单

1. **同步与查重**：先检查 `git status` 并拉取远端最新代码（`git pull --ff-only origin main`）；读取 `gifts/index.json`，确认当天北京时间日期（`TZ=Asia/Shanghai date +%F`）。若当天已有礼物记录则直接**跳过制作**（不制作、不写 `gift-log.md`、不推送，并执行第 7 步发送 `--status skipped` 飞书通知）；否则核查**最近 3 天**内全部条目的 `category`，选定不重复的类别和主题（以及当日数量与 `quota_tier`）。
2. **深度产品构思与创建文件**：先完成产品定位、视觉风格选择、核心交互循环及桌面与 `390×844` 手机端首屏布局推演（支持全新创作或往期礼物独立 `-v2` 目录迭代升级），再新建 `gifts/YYYY-MM-DD-<英文短名>/`，编写自包含的 `gift.html` 与规范的 `meta.json`。
3. **追加索引**：将带 `path` 字段的元数据追加到 `gifts/index.json` 末尾（保留全部历史条目）。
4. **静态与安全自检**：
   - 校验 `meta.json` 与 `gifts/index.json` 为合法 JSON 且字段完整，并核验 `gifts/index.json` 中**全部条目**（不仅限于当天新增）的 `path` 对应文件真实存在。
   - 确认 `gift.html` 体积 `< 512000` 字节。
   - 扫描确认不含 `http://`、`https://`、`fetch`、`XMLHttpRequest`、`WebSocket`、`EventSource`、`sendBeacon`、`window.open`、`@import`、`<script src=`、`<link href=`、`localStorage`、`sessionStorage`、`document.cookie`、`indexedDB`。
5. **浏览器实测验收**：在桌面端（如 `1280×800`）与移动端（如 `390×844`）视口下打开 `gift.html`，确认：
   - 无控制台报错、无外部请求、无横向滚动溢出；
   - **主要操作按钮在首屏直接可见，无需滚动**；
   - 核心交互完整可用；若含长按操作，确认已配置防系统菜单与防选中保护。
6. **校验并提交推送**：
   推送前先运行以下命令校验 `gifts/index.json` 中所有 `path` 对应的文件真实存在（任一缺失会直接报错中断）：
   ```bash
   python3 -c 'import json, os, sys; items = json.load(open("gifts/index.json", encoding="utf-8")); missing = [x.get("path") for x in items if not x.get("path") or not os.path.isfile(x["path"])]; sys.exit(f"Missing paths: {missing}") if missing else print(f"OK: verified {len(items)} gift path(s) in gifts/index.json")'
   git add AGENTS.md gifts/index.json gifts/YYYY-MM-DD-<英文短名>/meta.json gifts/YYYY-MM-DD-<英文短名>/gift.html
   git commit -m "feat(gift): YYYY-MM-DD <英文短名> (<礼物标题>)"
   git push origin main
   ```
   （首次推送空仓库时使用 `git push -u origin main`。）
7. **发送飞书群通知**：
   - 成功推送后，立即运行 `feishu_notify.py --status success --date YYYY-MM-DD --title "<礼物标题>" --category "<礼物类别>"`；
   - 若因查重、额度不足跳过，或执行过程中遇到不可恢复错误失败，也必须分别运行 `--status skipped --reason "..."` 或 `--status failed --reason "..."` 通知群内。
