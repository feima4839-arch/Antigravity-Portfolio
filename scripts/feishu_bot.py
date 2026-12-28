"""Feishu general task dispatcher & long-connection bot (dual mode: ws + worker)."""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import sys
import threading
import time
import urllib.request
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from feishu_config import (  # noqa: E402
    beijing_now_str,
    build_lark_client,
    check_five_hour_quota,
    load_config,
    load_last_state,
    read_gift_manifest,
    read_json_file,
    reply_message_text,
    save_last_state,
    send_group_text,
    write_json_atomic,
)
import lark_oapi as lark  # noqa: E402
from lark_oapi.api.im.v1 import P2ImMessageReceiveV1  # noqa: E402

_MENTION_TAG_RE = re.compile(r"@_user_\d+\s*")
_DEDUP_IDS: deque[str] = deque(maxlen=500)
_DEDUP_LOCK = threading.Lock()
_TASK_LOCK = threading.Lock()
_TASK_RUNNING = False

_CONFIRM_WORDS = {"确认", "继续", "同意", "执行", "确定", "ok", "yes", "confirm"}
_CANCEL_WORDS = {"取消", "拒绝", "算了", "停止", "不执行", "cancel", "no", "stop"}
_STATUS_WORDS = {"状态", "查看状态", "任务状态"}

_DANGER_RULES: List[Tuple[str, re.Pattern[str]]] = [
    (
        "删除文件/数据",
        re.compile(
            r"(删除|删掉|清空|移除|格式化|\brm\s+-|\bdel\s+|\brmdir\b|Remove-Item|"
            r"git\s+reset\s+--hard|git\s+push\s+(?:--force|-f)\b|git\s+clean\s+-f|drop\s+table|truncate\s+table)",
            re.IGNORECASE,
        ),
    ),
    (
        "付款/资金交易",
        re.compile(
            r"(付款|支付|转账|汇款|下单|购买|充值|扣款|发红包|\bpay\b|\bpurchase\b|\bcheckout\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "发送消息给第三方",
        re.compile(
            r"(发邮件|发微信|发\s*QQ|发短信|发消息给|通知别人|群发|联系别人|给.+发消息|给.+发邮件|"
            r"\bsend\s+email\b|\bsend\s+message\s+to\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "修改系统设置",
        re.compile(
            r"(修改系统设置|改系统设置|修改注册表|注册表|\bregedit\b|防火墙|环境变量|改密码|修改密码|"
            r"关机|重启电脑|卸载软件|禁用服务|修改\s*hosts|\bnetsh\b|\bbcdedit\b|\bshutdown\b|\breboot\b|Set-ExecutionPolicy)",
            re.IGNORECASE,
        ),
    ),
]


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


def summarize_task(text: str, max_len: int = 60) -> str:
    """Build a concise single-line summary for a user task."""
    clean = re.sub(r"\s+", " ", text or "").strip()
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1] + "…"


def detect_dangerous_operations(text: str) -> List[str]:
    """Detect high-risk operations requiring explicit owner confirmation."""
    if not text:
        return []
    hits: List[str] = []
    for label, pattern in _DANGER_RULES:
        if pattern.search(text):
            hits.append(label)
    return hits


def classify_owner_command(text: str) -> str:
    """Classify owner message into confirm / cancel / status / make_gift / general_task."""
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    lower = clean.lower()
    if lower in _CONFIRM_WORDS:
        return "confirm"
    if lower in _CANCEL_WORDS:
        return "cancel"
    if clean in _STATUS_WORDS:
        return "status"
    if clean == "做礼物":
        return "make_gift"
    return "general_task" if clean else "empty"


def format_status_reply(cfg: Dict[str, Any], is_running: bool) -> str:
    """Build the reply message for the '状态' command."""
    gift_count, latest_gift = read_gift_manifest(cfg["repo_dir"])
    last_state = load_last_state(cfg)
    pending_confirm = read_json_file(cfg.get("pending_confirm_file", ""))
    active_confirm = read_json_file(cfg.get("active_confirm_file", ""))

    lines = ["📊 【电子礼物机器人状态】"]
    if is_running:
        lines.append("⏳ 当前任务：正在后台执行任务中...")
    if active_confirm:
        lines.append(f"⏸️ 等待运行中确认：{active_confirm.get('reason', '高风险操作')}（回复「确认」继续）")
    elif pending_confirm:
        lines.append(f"⏸️ 等待启动确认：{pending_confirm.get('summary', '')}（回复「确认」继续）")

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


def _antigravity_rpc(method: str, body: Dict[str, Any]) -> Dict[str, Any]:
    """Call local Antigravity Language Server ConversationService RPC."""
    ls_addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    if not ls_addr or not csrf:
        raise RuntimeError(
            "未检测到 ANTIGRAVITY_LS_ADDRESS / ANTIGRAVITY_CSRF_TOKEN。"
            "请确认 Antigravity 已打开且 Sidecar `feishu-gift-bot` 已启用。"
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
    """Build self-contained prompt for the '做礼物' command."""
    repo_dir = cfg["repo_dir"]
    py_exe = sys.executable
    notify_script = str(Path(repo_dir) / "scripts" / "feishu_notify.py")
    return (
        f"你在 {repo_dir} 工作。这是来自飞书群「电子礼物」的手动「做礼物」指令。\n"
        f"请先阅读 {repo_dir}\\AGENTS.md 并严格遵守其中所有规范（最近 3 天不重复类别、单文件自包含 < 500KB、"
        f"零外链/零联网/零 localStorage、双端首屏可见、浏览器实测、更新 gifts/index.json、推送前强校验并 git commit && git push origin main）。\n"
        f"【产品与创作要求】：请先进行充分的产品与视觉构思，自由更换差异化视觉风格，不拘束于小游戏，以打造「精美的独立电子产品」为目标；"
        f"既可全新创作，也可挑选往期礼物新建独立版本目录（如 ...-v2/）重点打磨手机端体验与产品质感（严禁删改旧版）。\n"
        f"注意：这是群主手动发送「做礼物」触发的制作请求，即使今日已有礼物记录，仍请按规范制作 1 个与最近 3 天不同类别的新礼物并推送（若遇到额度不足或不可恢复错误再跳过/报错）。\n"
        f"无论最终结果是成功推送、跳过还是失败，结束前都必须运行以下命令向飞书群发通知：\n"
        f'- 成功："{py_exe}" "{notify_script}" --source manual --status success --title "<礼物标题>" --category "<礼物类别>"\n'
        f'- 跳过："{py_exe}" "{notify_script}" --source manual --status skipped --reason "<跳过原因>"\n'
        f'- 失败："{py_exe}" "{notify_script}" --source manual --status failed --reason "<失败原因>"'
    )


def _build_general_task_prompt(cfg: Dict[str, Any], task_text: str) -> str:
    """Build self-contained prompt for arbitrary owner tasks sent via Feishu."""
    repo_dir = cfg["repo_dir"]
    repo_url = cfg.get("github_repo_url", "https://github.com/feima4839-arch/Antigravity-Portfolio")
    py_exe = sys.executable
    notify_script = str(Path(repo_dir) / "scripts" / "feishu_notify.py")
    summary = summarize_task(task_text)
    return (
        f"你在 {repo_dir} 工作（对应 GitHub 仓库：{repo_url}）。"
        f"群主通过飞书群「电子礼物」给你下达了如下任务：\n\n"
        f"【任务内容】\n{task_text}\n\n"
        f"【执行要求】\n"
        f"1. 实际完成该任务（写代码、改文件、查资料、生成内容、做电子礼物等；若涉及电子礼物仓库修改请遵守 {repo_dir}\\AGENTS.md，严禁把仓库外飞书凭证写入仓库）。\n"
        f"2. 安全边界：如果在执行过程中需要执行【删除文件/数据、付款、发送消息给第三方、修改系统设置】等危险或不可逆操作，禁止直接执行！"
        f"必须先运行以下命令向群主申请确认并阻塞等待其回复「确认」：\n"
        f'   "{py_exe}" "{notify_script}" --wait-confirm --task "{summary}" --reason "<具体危险操作说明>"\n'
        f"   （返回码 0 表示群主已确认可继续；返回码非 0 表示已取消，须立即停止。）\n"
        f"3. 结果回传：任务完成后，必须运行以下命令向飞书群汇报（附上成品文件路径、GitHub 链接或作品集链接；如果生成了图片或截图，务必通过 --images 传入以图片消息直接发群）：\n"
        f'   "{py_exe}" "{notify_script}" --task-report --status success --task "{summary}" --summary "<一句话结果说明>" --paths "<文件路径1;路径2>" --links "<GitHub或作品集链接>" --images "<图片路径1;路径2>"\n'
        f"   若执行失败：\n"
        f'   "{py_exe}" "{notify_script}" --task-report --status failed --task "{summary}" --reason "<失败原因>"'
    )


def _worker_is_online(cfg: Dict[str, Any], max_age_sec: int = 25) -> bool:
    hb = read_json_file(cfg["heartbeat_file"])
    if not hb:
        return False
    ts = float(hb.get("epoch", 0.0))
    return (time.time() - ts) <= max_age_sec and bool(hb.get("ls_ready"))


def _enqueue_and_track_job(
    client: lark.Client,
    cfg: Dict[str, Any],
    *,
    kind: str,
    task_text: str,
    message_id: str,
) -> None:
    """Reply receipt, enqueue job for the Antigravity worker, and monitor completion."""
    global _TASK_RUNNING
    chat_id = cfg["chat_id"]
    summary = summarize_task(task_text)
    prev_state = load_last_state(cfg) or {}
    prev_updated_at = prev_state.get("updated_at", "")
    prev_count, _ = read_gift_manifest(cfg["repo_dir"])

    try:
        reply_message_text(
            client,
            message_id,
            f"已收到，正在处理：{summary}",
            fallback_chat_id=chat_id,
        )

        jobs_dir = Path(cfg["jobs_dir"])
        pending_dir = jobs_dir / "pending"
        done_dir = jobs_dir / "done"
        pending_dir.mkdir(parents=True, exist_ok=True)
        done_dir.mkdir(parents=True, exist_ok=True)

        job_id = f"{int(time.time() * 1000)}_{os.getpid()}"
        prompt = _build_make_gift_prompt(cfg) if kind == "make_gift" else _build_general_task_prompt(cfg, task_text)
        job_payload = {
            "job_id": job_id,
            "kind": kind,
            "task": task_text,
            "summary": summary,
            "title": "飞书指令：做礼物" if kind == "make_gift" else f"飞书派活：{summary[:30]}",
            "prompt": prompt,
            "created_at": beijing_now_str(),
        }
        write_json_atomic(pending_dir / f"{job_id}.json", job_payload)
        _log(cfg, f"Enqueued job_id={job_id} kind={kind} summary='{summary}'")

        if not _worker_is_online(cfg):
            send_group_text(
                client,
                chat_id,
                "⏳ 提示：当前 Antigravity 后台执行器未在线，任务已放入队列；打开 Antigravity（并保持 Sidecar 启用）后会自动接单执行。",
            )

        done_file = done_dir / f"{job_id}.json"
        deadline = time.time() + 30 * 60
        done_data: Optional[Dict[str, Any]] = None
        while time.time() < deadline:
            if done_file.is_file():
                done_data = read_json_file(done_file)
                if done_data is not None:
                    break
            time.sleep(2)

        if done_data is None:
            send_group_text(client, chat_id, f"⚠️ 【任务超时】等待执行结果超时：{summary}")
            return

        if done_data.get("error"):
            send_group_text(client, chat_id, f"❌ 【任务失败】{summary}\n原因：{done_data['error']}")
            return

        latest_state = load_last_state(cfg) or {}
        if latest_state.get("updated_at", "") == prev_updated_at:
            new_count, latest_gift = read_gift_manifest(cfg["repo_dir"])
            if kind == "make_gift" and new_count > prev_count and latest_gift:
                send_group_text(
                    client,
                    chat_id,
                    f"🎁 【做礼物完成】\n🏷️ 礼物标题：{latest_gift.get('title', '')}\n"
                    f"🎨 礼物类型：{latest_gift.get('category', '')}\n📦 当前礼物清单总数：{new_count} 个",
                )
            else:
                conv_id = done_data.get("conversation_id", "")
                send_group_text(
                    client,
                    chat_id,
                    f"✅ 【处理完成】{summary}\n📂 工作目录：{cfg['repo_dir']}\n"
                    f"🔗 仓库链接：{cfg.get('github_repo_url', '')}\n🆔 会话：{conv_id}",
                )
    except Exception as exc:
        _log(cfg, f"Job monitor error: {exc}")
        try:
            reply_message_text(client, message_id, f"❌ 任务调度异常：{exc}", fallback_chat_id=chat_id)
        except Exception:
            pass
    finally:
        with _TASK_LOCK:
            _TASK_RUNNING = False


def _launch_task_thread(client: lark.Client, cfg: Dict[str, Any], *, kind: str, task_text: str, message_id: str) -> None:
    global _TASK_RUNNING
    with _TASK_LOCK:
        if _TASK_RUNNING:
            threading.Thread(
                target=reply_message_text,
                args=(client, message_id, "⏳ 当前已有任务正在执行，请等待完成后再试。", cfg["chat_id"]),
                daemon=True,
            ).start()
            return
        _TASK_RUNNING = True
    threading.Thread(
        target=_enqueue_and_track_job,
        args=(client, cfg),
        kwargs={"kind": kind, "task_text": task_text, "message_id": message_id},
        daemon=True,
    ).start()


def _gate_and_start_task(client: lark.Client, cfg: Dict[str, Any], *, kind: str, task_text: str, message_id: str, bypass_quota: bool = False, bypass_danger: bool = False) -> None:
    """Apply safety and 5h-quota gates before dispatching a task."""
    chat_id = cfg["chat_id"]
    summary = summarize_task(task_text)
    pending_path = Path(cfg["pending_confirm_file"])

    if not bypass_quota:
        quota_pct = check_five_hour_quota(cfg)
        if quota_pct is not None and quota_pct <= 25.0:
            write_json_atomic(
                pending_path,
                {
                    "gate": "quota",
                    "kind": kind,
                    "task": task_text,
                    "summary": summary,
                    "quota_pct": quota_pct,
                    "message_id": message_id,
                    "created_at": beijing_now_str(),
                },
            )
            reply_message_text(
                client,
                message_id,
                f"⚠️ 【额度提醒】当前 5 小时额度仅剩 {quota_pct:.1f}%（≤ 25%），额度较紧张。\n"
                f"📌 任务：{summary}\n"
                f"请回复「@反重力礼物员 确认」或「@反重力礼物员 继续」后再执行（不回复将一直等待；回复「@反重力礼物员 取消」可取消）。",
                fallback_chat_id=chat_id,
            )
            return

    if not bypass_danger:
        dangers = detect_dangerous_operations(task_text)
        if dangers:
            reason = "、".join(dangers)
            write_json_atomic(
                pending_path,
                {
                    "gate": "danger",
                    "kind": kind,
                    "task": task_text,
                    "summary": summary,
                    "reason": reason,
                    "message_id": message_id,
                    "created_at": beijing_now_str(),
                },
            )
            reply_message_text(
                client,
                message_id,
                f"⚠️ 【安全确认】检测到该任务可能涉及高风险操作（{reason}）：\n"
                f"📌 任务：{summary}\n"
                f"请回复「@反重力礼物员 确认」后我再执行（不回复将一直等待，不会自行执行；回复「@反重力礼物员 取消」可取消）。",
                fallback_chat_id=chat_id,
            )
            return

    _launch_task_thread(client, cfg, kind=kind, task_text=task_text, message_id=message_id)


def handle_message_event(client: lark.Client, cfg: Dict[str, Any], data: P2ImMessageReceiveV1) -> None:
    """Handle incoming im.message.receive_v1 events safely without blocking WS loop."""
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
    cmd_type = classify_owner_command(command)
    _log(cfg, f"Accepted command ({cmd_type}) from owner: '{command}' (msg_id={msg_id})")

    if cmd_type == "empty":
        threading.Thread(
            target=reply_message_text,
            args=(client, msg_id, "请告诉我需要处理的任务，或发送「状态」。", chat_id),
            daemon=True,
        ).start()
        return

    if cmd_type == "status":
        def _reply_status() -> None:
            with _TASK_LOCK:
                running = _TASK_RUNNING
            reply_message_text(client, msg_id, format_status_reply(cfg, running), fallback_chat_id=chat_id)

        threading.Thread(target=_reply_status, daemon=True).start()
        return

    if cmd_type == "confirm":
        def _handle_confirm() -> None:
            active_file = Path(cfg["active_confirm_file"])
            if active_file.is_file():
                write_json_atomic(cfg["confirm_response_file"], {"decision": "approved", "at": beijing_now_str()})
                reply_message_text(client, msg_id, "✅ 已收到确认，正在继续执行。", fallback_chat_id=chat_id)
                return

            pending_file = Path(cfg["pending_confirm_file"])
            pending = read_json_file(pending_file)
            if not pending:
                reply_message_text(client, msg_id, "ℹ️ 当前没有待确认的任务。", fallback_chat_id=chat_id)
                return

            gate = pending.get("gate", "")
            pending_file.unlink(missing_ok=True)
            _gate_and_start_task(
                client,
                cfg,
                kind=pending.get("kind", "general_task"),
                task_text=pending.get("task", ""),
                message_id=msg_id,
                bypass_quota=True,
                bypass_danger=(gate == "danger"),
            )

        threading.Thread(target=_handle_confirm, daemon=True).start()
        return

    if cmd_type == "cancel":
        def _handle_cancel() -> None:
            active_file = Path(cfg["active_confirm_file"])
            if active_file.is_file():
                write_json_atomic(cfg["confirm_response_file"], {"decision": "cancelled", "at": beijing_now_str()})
                reply_message_text(client, msg_id, "🛑 已取消该高风险操作。", fallback_chat_id=chat_id)
                return

            pending_file = Path(cfg["pending_confirm_file"])
            if pending_file.is_file():
                pending_file.unlink(missing_ok=True)
                reply_message_text(client, msg_id, "🛑 已取消待确认任务。", fallback_chat_id=chat_id)
                return

            reply_message_text(client, msg_id, "ℹ️ 当前没有待取消的任务。", fallback_chat_id=chat_id)

        threading.Thread(target=_handle_cancel, daemon=True).start()
        return

    threading.Thread(
        target=_gate_and_start_task,
        args=(client, cfg),
        kwargs={"kind": cmd_type, "task_text": command, "message_id": msg_id},
        daemon=True,
    ).start()


def _manage_pid_file(pid_file: str | Path, replace: bool) -> None:
    """Ensure only one instance of the given mode runs at a time."""
    pid_path = Path(pid_file)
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
                    raise RuntimeError(f"Another instance is running (pid={old_pid}). Use --replace to take over.")
                except OSError:
                    pass
    pid_path.write_text(str(os.getpid()), encoding="utf-8")


def _run_ws_mode(cfg: Dict[str, Any], replace: bool) -> int:
    _manage_pid_file(cfg["ws_pid_file"], replace=replace)
    client = build_lark_client(cfg)

    def _on_message(data: P2ImMessageReceiveV1) -> None:
        handle_message_event(client, cfg, data)

    event_handler = (
        lark.EventDispatcherHandler.builder("", "")
        .register_p2_im_message_receive_v1(_on_message)
        .build()
    )

    backoff = 5
    while True:
        try:
            ws_client = lark.ws.Client(
                cfg["app_id"],
                cfg["app_secret"],
                event_handler=event_handler,
                log_level=lark.LogLevel.INFO,
            )
            _log(cfg, f"Starting Feishu WS long connection (mode=ws, pid={os.getpid()}, chat_id={cfg.get('chat_id')})")
            ws_client.start()
            _log(cfg, "WS client exited normally; reconnecting in 5s...")
            backoff = 5
        except KeyboardInterrupt:
            _log(cfg, "WS mode stopped by KeyboardInterrupt.")
            return 0
        except Exception as exc:
            _log(cfg, f"WS client crashed: {exc}; reconnecting in {backoff}s...")
        time.sleep(backoff)
        backoff = min(30, backoff * 2)


def _run_worker_mode(cfg: Dict[str, Any], replace: bool) -> int:
    _manage_pid_file(cfg["worker_pid_file"], replace=replace)
    jobs_dir = Path(cfg["jobs_dir"])
    pending_dir = jobs_dir / "pending"
    done_dir = jobs_dir / "done"
    pending_dir.mkdir(parents=True, exist_ok=True)
    done_dir.mkdir(parents=True, exist_ok=True)

    _log(cfg, f"Starting Antigravity job worker (mode=worker, pid={os.getpid()})")
    last_hb = 0.0
    while True:
        now = time.time()
        if now - last_hb >= 5.0:
            ls_ready = bool(os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip() and os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip())
            write_json_atomic(
                cfg["heartbeat_file"],
                {
                    "pid": os.getpid(),
                    "epoch": now,
                    "updated_at": beijing_now_str(),
                    "ls_ready": ls_ready,
                },
            )
            last_hb = now

        job_files = sorted(pending_dir.glob("*.json"))
        for jf in job_files:
            job = read_json_file(jf)
            jf.unlink(missing_ok=True)
            if not job:
                continue
            job_id = job.get("job_id", jf.stem)
            _log(cfg, f"Worker picked up job_id={job_id}")
            try:
                model_tier = "pro" if job.get("kind") == "make_gift" else "flash"
                create_body: Dict[str, Any] = {
                    "title": job.get("title", "飞书派活"),
                    "model": model_tier,
                    "tags": ["feishu-bot", job.get("kind", "general")],
                    "prompt": [{"text": job.get("prompt", "")}],
                }
                if cfg.get("project_id"):
                    create_body["projectId"] = cfg["project_id"]
                created = _antigravity_rpc("CreateConversation", create_body)
                conv_id = created.get("conversation", {}).get("id", "")
                if not conv_id:
                    raise RuntimeError("CreateConversation 未返回 conversation id")
                _log(cfg, f"Worker started conversation={conv_id} for job_id={job_id}")

                deadline = time.time() + 25 * 60
                final_state = "UNKNOWN"
                while time.time() < deadline:
                    time.sleep(8)
                    write_json_atomic(
                        cfg["heartbeat_file"],
                        {
                            "pid": os.getpid(),
                            "epoch": time.time(),
                            "updated_at": beijing_now_str(),
                            "ls_ready": True,
                            "active_job": job_id,
                        },
                    )
                    info = _antigravity_rpc("GetConversation", {"conversationId": conv_id})
                    final_state = info.get("state", {}).get("runState", "")
                    if final_state == "RUN_STATE_IDLE":
                        break

                write_json_atomic(
                    done_dir / f"{job_id}.json",
                    {
                        "job_id": job_id,
                        "conversation_id": conv_id,
                        "run_state": final_state,
                        "finished_at": beijing_now_str(),
                    },
                )
            except Exception as exc:
                _log(cfg, f"Worker error for job_id={job_id}: {exc}")
                write_json_atomic(
                    done_dir / f"{job_id}.json",
                    {
                        "job_id": job_id,
                        "error": str(exc),
                        "finished_at": beijing_now_str(),
                    },
                )
        time.sleep(1.0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Feishu long-connection bot for Antigravity-Portfolio")
    parser.add_argument("--mode", choices=["ws", "worker"], default="ws", help="Run mode: ws (Feishu WS) or worker (Antigravity executor)")
    parser.add_argument("--replace", action="store_true", help="Terminate existing PID of the same mode before starting")
    args = parser.parse_args(argv)

    cfg = load_config()
    if args.mode == "worker":
        return _run_worker_mode(cfg, replace=args.replace)
    return _run_ws_mode(cfg, replace=args.replace)


if __name__ == "__main__":
    raise SystemExit(main())
