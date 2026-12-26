# 飞书电子礼物机器人说明

本目录脚本均使用飞书开放平台官方 Python SDK（`lark-oapi`）接入，不包含任何应用凭证。

## 1. 仓库外凭证配置
- 配置文件路径：`C:\Users\86183\.config\feishu-gift-bot\config.json`（可通过环境变量 `FEISHU_BOT_CONFIG` 覆盖）
- 支持环境变量覆盖：`FEISHU_APP_ID`、`FEISHU_APP_SECRET`、`FEISHU_CHAT_ID`、`FEISHU_OWNER_OPEN_ID`、`FEISHU_GIFT_REPO_DIR`、`FEISHU_PROJECT_ID`
- 运行日志：`C:\Users\86183\.config\feishu-gift-bot\bot.log`
- 最近任务状态：`C:\Users\86183\.config\feishu-gift-bot\last_task_state.json`

## 2. 常用命令
- 查询群 `chat_id`：
  ```powershell
  C:\Users\86183\.config\feishu-gift-bot\.venv\Scripts\python.exe D:\feishu\scripts\feishu_notify.py --find-chat "电子礼物"
  ```
- 发送测试消息：
  ```powershell
  C:\Users\86183\.config\feishu-gift-bot\.venv\Scripts\python.exe D:\feishu\scripts\feishu_notify.py --text "反重力礼物员已上线"
  ```
- 发送每日任务结果通知：
  ```powershell
  C:\Users\86183\.config\feishu-gift-bot\.venv\Scripts\python.exe D:\feishu\scripts\feishu_notify.py --status success --date 2026-12-26 --title "礼物标题" --category "礼物类型"
  ```

## 3. 长连接保活方案（二选一，勿双开）
1. **随 Antigravity 自动启动（推荐）**：
   - 在 Antigravity Automations 面板启用 `Feishu Gift Bot (长连接)`（Sidecar ID: `feishu-gift-bot`）。
   - 该方式会自动注入 `ANTIGRAVITY_LS_ADDRESS` 与 `ANTIGRAVITY_CSRF_TOKEN`，支持在群里 `@机器人 做礼物` 直接拉起 Antigravity 会话制作并推送礼物。
2. **Windows 登录开机自启（仅查状态/保活）**：
   - 运行 `powershell -ExecutionPolicy Bypass -File D:\feishu\scripts\install_windows_autostart.ps1` 注册计划任务 `FeishuGiftBot`。
   - 卸载：`powershell -ExecutionPolicy Bypass -File D:\feishu\scripts\uninstall_windows_autostart.ps1`。
   - 注意：纯开机自启进程若未在 Antigravity 进程环境中运行，`@机器人 状态` 可正常回复，但 `@机器人 做礼物` 需先开启 Antigravity 并采用方案 1。
