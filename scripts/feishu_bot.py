"""Long-connection Feishu bot daemon for the '电子礼物' group."""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from pathlib import Path
from typing import Any, Dict, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from feishu_config import (  # noqa: E402
    beijing_now_str,
    build_lark_client,
    load_config,
    load_last_state,
    read_gift_manifest,
    reply_message_text,
    save_last_state,
    send_group_text,
)
import lark_oapi as lark  # noqa: E402
from lark_oapi.api.im.v1 import P2ImMessageReceiveV1  # noqa: E402

_MENTION_TAG_RE = re.compile(r"@_user_\d+\s*")
_DEDUP_IDS: deque[str] = deque(maxlen=500)
_DEDUP_LOCK = threading.Lock()
_TASK_LOCK = threading.Lock()
_TASK_RUNNING = False


def parse_command_text(raw_content: str) -> str:
    """Extract clean user command text from Feishu message content JSON."""
    if not raw_content:
        return ""
    try:
        payload = json.loads(raw_content)
        text = payload.get("text", "") if isinstance(payload, dict) else ""
    except Exception:
        text = raw_content
    cleaned = _MENTION_TAG_RE.sub("", text).strip()
    return re.sub(r"\s+", " ", cleaned)


def should_accept_event(
    *,
    chat_id: str,
    sender_open_id: str,
    sender_type: str,
    mentions: Any,
    cfg: Dict[str, Any],
) -> tuple[bool, str]:
    """Check whether an incoming message event should trigger a bot response."""
    target_chat = cfg.get("chat_id", "").strip()
    owner_open_id = cfg.get("owner_open_id", "").strip()

    if target_chat and chat_id != target_chat:
        return False, f"ignored: chat_id mismatch ({chat_id})"
    if sender_type != "user":
        return False, f"ignored: non-user sender_type ({sender_type})"
    if not owner_open_id or sender_open_id != owner_open_id:
        return False, f"ignored: unauthorized sender ({sender_open_id})"
    if not mentions:
        return False, "ignored: message did not @mention bot"
    return True, "accepted"


def format_status_reply(cfg: Dict[str, Any], is_running: bool) -> str:
    """Build the reply message for the '状态' command."""
    gift_count, latest_gift = read_gift_manifest(cfg["repo_dir"])
    last_state = load_last_state(cfg)

    lines = ["📊 【电子礼物机器人状态】"]
    if is_running:
        lines.append("⏳ 当前任务：正在执行「做礼物」中...")

    if last_state:
        status_map = {
            "success": "✅ 成功",
            "skipped": "⏭️ 已跳过",
            "failed": "❌ 失败",
        }
        status_label = status_map.get(last_state.get("status", ""), last_state.get("status", "未知"))
        lines.append(f"🕒 最近一次任务时间：{last_state.get('updated_at', '未知')}")
        lines.append(f"📅 任务日期：{last_state.get('date', '未知')}（{status_label}）")
        if last_state.get("status") == "success":
            lines.append(
                f"🎁 最近产物：{last_state.get('title', '未知')}【{last_state.get('category', '未知')}】"
            )
        elif last_state.get("reason"):
            lines.append(f"📝 原因：{last_state.get('reason')}")
    else:
        lines.append("🕒 最近一次任务：暂无本地任务通知记录")

    lines.append(f"📦 礼物清单数量：{gift_count} 个")
    if latest_gift:
        lines.append(
            f"🆕 最新收录：{latest_gift.get('date', '')}《{latest_gift.get('title', '')}》[{latest_gift.get('category', '')}]"
        )
    return "\n".join(lines)


def _antigravity_rpc(method: str, body: Dict[str, Any]) -> Dict[str, Any]:
    """Call local Antigravity Language Server ConversationService RPC."""
    ls_addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    if not ls_addr or not csrf:
        raise RuntimeError(
            "未检测到 ANTIGRAVITY_LS_ADDRESS / ANTIGRAVITY_CSRF_TOKEN 环境变量。"
            "请通过 Antigravity Sidecar 启动本机器人，或在 Antigravity 会话环境中运行。"
        )
    url = f"http://{ls_addr}/product.v1.ConversationService/{method}"
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": csrf,
        },
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _build_make_gift_prompt(cfg: Dict[str, Any]) -> str:
    """Create a self-contained prompt for Antigravity to craft and push one gift."""
    repo_dir = cfg["repo_dir"]
    py_exe = sys.executable
    notify_script = str(Path(repo_dir) / "scripts" / "feishu_notify.py")
    return (
        f"你在 {repo_dir} 工作。这是来自飞书群「电子礼物」的手动「做礼物」指令。\n"
        f"请先阅读 {repo_dir}\\AGENTS.md 并严格遵守其中所有规范（最近 3 天不重复类别、单文件自包含 < 500KB、"
        f"零外链/零联网/零 localStorage、双端首屏可见、浏览器实测、更新 gifts/index.json、推送前强校验并 git commit && git push origin main）。\n"
        f"注意：这是群主手动发送「做礼物」触发的制作请求，即使今日已有礼物记录，仍请按规范制作 1 个与最近 3 天不同类别的新礼物并推送（若遇到额度不足或不可恢复错误再跳过/报错）。\n"
        f"无论最终结果是成功推送、跳过还是失败，结束前都必须运行以下命令向飞书群发通知：\n"
        f'- 成功："{py_exe}" "{notify_script}" --source manual --status success --title "<礼物标题>" --category "<礼物类别>"\n'
        f'- 跳过："{py_exe}" "{notify_script}" --source manual --status skipped --reason "<跳过原因>"\n'
        f'- 失败："{py_exe}" "{notify_script}" --source manual --status failed --reason "<失败原因>"'
    )


def _log(cfg: Dict[str, Any], message: str) -> None:
    """Write timestamped log line to stdout and log_file."""
    line = f"[{beijing_now_str()}] {message}"
    print(line, flush=True)
    log_path = Path(cfg["log_file"])
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def _run_make_gift_worker(client: lark.Client, cfg: Dict[str, Any], message_id: str) -> None:
    """Background worker that triggers Antigravity to craft a gift and reports outcome."""
    global _TASK_RUNNING
    chat_id = cfg["chat_id"]
    prev_state = load_last_state(cfg) or {}
    prev_updated_at = prev_state.get("updated_at", "")
    prev_count, _ = read_gift_manifest(cfg["repo_dir"])

    try:
        reply_message_text(
            client,
            message_id,
            "🎁 收到「做礼物」指令，已提交给 Antigravity 按 AGENTS.md 规则制作并推送，完成后会在群里汇报结果。",
            fallback_chat_id=chat_id,
        )
        create_body: Dict[str, Any] = {
            "title": "飞书指令：做礼物",
            "model": "flash",
            "tags": ["feishu-bot", "gift"],
            "prompt": [{"text": _build_make_gift_prompt(cfg)}],
        }
        if cfg.get("project_id"):
            create_body["projectId"] = cfg["project_id"]

        created = _antigravity_rpc("CreateConversation", create_body)
        conv_id = created.get("conversation", {}).get("id", "")
        _log(cfg, f"Triggered CreateConversation id={conv_id}")

        if not conv_id:
            raise RuntimeError("CreateConversation 未返回 conversation id")

        deadline = time.time() + 20 * 60
        final_state = "UNKNOWN"
        while time.time() < deadline:
            time.sleep(10)
            info = _antigravity_rpc("GetConversation", {"conversationId": conv_id})
            final_state = info.get("state", {}).get("runState", "")
            if final_state == "RUN_STATE_IDLE":
                break

        latest_state = load_last_state(cfg) or {}
        if latest_state.get("updated_at", "") == prev_updated_at:
            new_count, latest_gift = read_gift_manifest(cfg["repo_dir"])
            if new_count > prev_count and latest_gift:
                title = latest_gift.get("title", "")
                category = latest_gift.get("category", "")
                msg = (
                    f"🎁 【做礼物完成】\n"
                    f"🏷️ 礼物标题：{title}\n"
                    f"🎨 礼物类型：{category}\n"
                    f"📦 当前礼物清单总数：{new_count} 个"
                )
                send_group_text(client, chat_id, msg)
                save_last_state(
                    cfg,
                    {
                        "date": latest_gift.get("date", ""),
                        "status": "success",
                        "source": "manual",
                        "title": title,
                        "category": category,
                        "reason": "",
                        "detail": f"conversation={conv_id}",
                        "gift_count": new_count,
                        "updated_at": beijing_now_str(),
                    },
                )
            else:
                reason = f"任务会话结束（{final_state}），未检测到新增礼物或主动通知。"
                send_group_text(client, chat_id, f"⚠️ 【做礼物未产出】{reason}")
                save_last_state(
                    cfg,
                    {
                        "date": beijing_now_str()[:10],
                        "status": "failed",
                        "source": "manual",
                        "title": "",
                        "category": "",
                        "reason": reason,
                        "detail": f"conversation={conv_id}",
                        "gift_count": new_count,
                        "updated_at": beijing_now_str(),
                    },
                )
    except Exception as exc:
        _log(cfg, f"Make gift worker error: {exc}")
        try:
            reply_message_text(
                client,
                message_id,
                f"❌ 触发「做礼物」失败：{exc}",
                fallback_chat_id=chat_id,
            )
        except Exception:
            pass
    finally:
        with _TASK_LOCK:
            _TASK_RUNNING = False


def handle_message_event(client: lark.Client, cfg: Dict[str, Any], data: P2ImMessageReceiveV1) -> None:
    """Handle incoming im.message.receive_v1 events safely without blocking WS loop."""
    global _TASK_RUNNING
    event = data.event
    if not event or not event.message or not event.sender:
        return

    msg = event.message
    sender = event.sender
    msg_id = msg.message_id or ""
    with _DEDUP_LOCK:
        if msg_id in _DEDUP_IDS:
            return
        if msg_id:
            _DEDUP_IDS.append(msg_id)

    sender_open_id = sender.sender_id.open_id if sender.sender_id and sender.sender_id.open_id else ""
    sender_type = sender.sender_type or ""
    chat_id = msg.chat_id or ""

    accepted, reason = should_accept_event(
        chat_id=chat_id,
        sender_open_id=sender_open_id,
        sender_type=sender_type,
        mentions=msg.mentions,
        cfg=cfg,
    )
    if not accepted:
        _log(cfg, f"msg_id={msg_id} {reason}")
        return

    command = parse_command_text(msg.content or "")
    _log(cfg, f"Accepted command from owner: '{command}' (msg_id={msg_id})")

    if "状态" in command:
        def _reply_status() -> None:
            with _TASK_LOCK:
                running = _TASK_RUNNING
            text = format_status_reply(cfg, running)
            reply_message_text(client, msg_id, text, fallback_chat_id=chat_id)

        threading.Thread(target=_reply_status, daemon=True).start()
        return

    if "做礼物" in command:
        with _TASK_LOCK:
            if _TASK_RUNNING:
                threading.Thread(
                    target=reply_message_text,
                    args=(client, msg_id, "⏳ 当前已有「做礼物」任务正在执行，请等待完成后再试。", chat_id),
                    daemon=True,
                ).start()
                return
            _TASK_RUNNING = True
        threading.Thread(
            target=_run_make_gift_worker,
            args=(client, cfg, msg_id),
            daemon=True,
        ).start()
        return

    threading.Thread(
        target=reply_message_text,
        args=(client, msg_id, "🤖 支持指令：@机器人 做礼物 / @机器人 状态", chat_id),
        daemon=True,
    ).start()


def _manage_pid_file(cfg: Dict[str, Any], replace: bool) -> None:
    """Ensure only one long-connection instance runs at a time."""
    pid_path = Path(cfg["pid_file"])
    pid_path.parent.mkdir(parents=True, exist_ok=True)
    if pid_path.is_file():
        try:
            old_pid = int(pid_path.read_text(encoding="utf-8").strip())
        except Exception:
            old_pid = 0
        if old_pid and old_pid != os.getpid():
            if replace:
                try:
                    os.kill(old_pid, signal.SIGTERM)
                    time.sleep(0.8)
                except OSError:
                    pass
            else:
                try:
                    os.kill(old_pid, 0)
                    raise RuntimeError(f"Another feishu_bot instance is running (pid={old_pid}). Use --replace to take over.")
                except OSError:
                    pass
    pid_path.write_text(str(os.getpid()), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Feishu long-connection bot for Antigravity-Portfolio")
    parser.add_argument("--replace", action="store_true", help="Terminate existing bot PID before starting")
    args = parser.parse_args(argv)

    cfg = load_config()
    _manage_pid_file(cfg, replace=args.replace)
    client = build_lark_client(cfg)

    def _on_message(data: P2ImMessageReceiveV1) -> None:
        handle_message_event(client, cfg, data)

    event_handler = (
        lark.EventDispatcherHandler.builder("", "")
        .register_p2_im_message_receive_v1(_on_message)
        .build()
    )
    ws_client = lark.ws.Client(
        cfg["app_id"],
        cfg["app_secret"],
        event_handler=event_handler,
        log_level=lark.LogLevel.INFO,
    )
    _log(cfg, f"Starting Feishu WS long connection (pid={os.getpid()}, chat_id={cfg.get('chat_id')})")
    ws_client.start()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
