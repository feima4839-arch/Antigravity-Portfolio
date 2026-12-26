# 飞书电子礼物与通用派活机器人说明

本目录脚本均使用飞书开放平台官方 Python SDK（`lark-oapi`）接入，不包含任何应用凭证。

## 1. 仓库外凭证与运行时文件
- 配置文件：`C:\Users\86183\.config\feishu-gift-bot\config.json`（可通过 `FEISHU_BOT_CONFIG` 覆盖）
- 环境变量覆盖：`FEISHU_APP_ID`、`FEISHU_APP_SECRET`、`FEISHU_CHAT_ID`、`FEISHU_OWNER_OPEN_ID`、`FEISHU_GIFT_REPO_DIR`、`FEISHU_PROJECT_ID`
- 运行日志：`C:\Users\86183\.config\feishu-gift-bot\bot.log`
- 任务状态：`C:\Users\86183\.config\feishu-gift-bot\last_task_state.json`

## 2. 群内指令（仅响应群主本人）
- **`@反重力礼物员 任意任务描述`**：立即回复「已收到，正在处理：<任务摘要>」，完成后汇报结果并附文件路径/链接/图片。
- **`@反重力礼物员 做礼物`**：按 `AGENTS.md` 规范制作新礼物并推送到 GitHub。
- **`@反重力礼物员 状态`**：查看最近一次任务结果与礼物清单数量。
- **高风险 / 低额度确认**：涉及删除文件、付款、第三方发消息、修改系统设置，或 5 小时额度 ≤ 25% 时，会暂停并等待你回复 **`确认`**（或 **`取消`**）。

## 3. 常驻运行与手动管理
- **Windows 开机自启（长连接接收端 `--mode ws`）**：
  - 安装并立即启动：`powershell -ExecutionPolicy Bypass -File D:\feishu\scripts\install_windows_autostart.ps1`
  - 崩溃自动重启：内置断线指数退避重连 + 任务计划程序 `RestartCount=999` 双重保障。
  - 手动停止：`powershell -ExecutionPolicy Bypass -File D:\feishu\scripts\stop_bot.ps1`
  - 卸载自启：`powershell -ExecutionPolicy Bypass -File D:\feishu\scripts\uninstall_windows_autostart.ps1`
- **Antigravity 执行器（`--mode worker`）**：
  - 由 Antigravity Automations 中的 `Feishu Gift Bot (执行器)`（Sidecar ID: `feishu-gift-bot`）托管，负责拉起 Antigravity 会话执行通用任务。
- **查看实时日志**：
  - 最近 50 行：`powershell -ExecutionPolicy Bypass -File D:\feishu\scripts\view_bot_logs.ps1`
  - 实时跟踪：`powershell -ExecutionPolicy Bypass -File D:\feishu\scripts\view_bot_logs.ps1 -Follow`
