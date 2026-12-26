"""CLI tool for Feishu group notifications, image uploads, task reports, and safety confirmations."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))

from feishu_config import (  # noqa: E402
    beijing_now_str,
    beijing_today_str,
    build_lark_client,
    find_chat_by_name,
    load_config,
    read_gift_manifest,
    read_json_file,
    save_config_updates,
    save_last_state,
    send_group_image,
    send_group_text,
    write_json_atomic,
)


def _split_semicolon_list(raw: str) -> List[str]:
    if not raw:
        return []
    return [item.strip() for item in raw.split(";") if item.strip()]


def format_task_notification(
    *,
    status: str,
    date_str: str,
    source: str,
    title: str = "",
    category: str = "",
    reason: str = "",
    detail: str = "",
    gift_count: int = 0,
) -> str:
    """Format a clear Chinese notification message for the daily gift workflow."""
    source_label = "每日 23:30 定时任务" if source == "daily" else "手动 / 飞书指令触发"
    if status == "success":
        lines = [
            "🎁 【电子礼物日报】今日礼物已送达",
            f"📅 日期：{date_str}",
            f"⚙️ 触发方式：{source_label}",
            "✅ 结果：制作并推送成功",
            f"🏷️ 礼物标题：{title or '（未填写）'}",
            f"🎨 礼物类型：{category or '（未填写）'}",
        ]
    elif status == "skipped":
        lines = [
            "⏸️ 【电子礼物日报】今日任务已跳过",
            f"📅 日期：{date_str}",
            f"⚙️ 触发方式：{source_label}",
            "⏭️ 结果：已跳过",
            f"📝 跳过原因：{reason or '未说明原因'}",
        ]
    elif status == "failed":
        lines = [
            "❌ 【电子礼物日报】今日任务执行失败",
            f"📅 日期：{date_str}",
            f"⚙️ 触发方式：{source_label}",
            "⚠️ 结果：执行失败",
            f"🧨 失败原因：{reason or '未说明原因'}",
        ]
    else:
        raise ValueError(f"Unsupported status: {status}")

    if detail:
        lines.append(f"📌 补充说明：{detail}")
    lines.append(f"📦 当前礼物清单总数：{gift_count} 个")
    return "\n".join(lines)


def format_general_task_report(
    *,
    status: str,
    task: str,
    summary: str = "",
    paths: List[str] | None = None,
    links: List[str] | None = None,
    reason: str = "",
) -> str:
    """Format a completion/failure report for general tasks dispatched from Feishu."""
    status_titles = {
        "success": "✅ 【任务完成汇报】",
        "failed": "❌ 【任务执行失败】",
        "cancelled": "🛑 【任务已取消】",
    }
    header = status_titles.get(status, f"📋 【任务汇报：{status}】")
    lines = [header, f"📝 任务：{task or '（未填写）'}"]
    if summary:
        lines.append(f"📌 结果摘要：{summary}")
    if reason:
        lines.append(f"⚠️ 说明/原因：{reason}")
    if paths:
        lines.append("📂 成品文件：")
        for p in paths:
            lines.append(f"  - {p}")
    if links:
        lines.append("🔗 相关链接：")
        for lk in links:
            lines.append(f"  - {lk}")
    lines.append(f"🕒 完成时间：{beijing_now_str()}")
    return "\n".join(lines)


def build_state_payload(
    *,
    status: str,
    date_str: str,
    source: str,
    title: str,
    category: str,
    reason: str,
    detail: str,
    gift_count: int,
    message_id: str,
    kind: str = "gift",
) -> Dict[str, Any]:
    """Build the JSON payload persisted to last_task_state.json."""
    return {
        "kind": kind,
        "date": date_str,
        "status": status,
        "source": source,
        "title": title,
        "category": category,
        "reason": reason,
        "detail": detail,
        "gift_count": gift_count,
        "message_id": message_id,
        "updated_at": beijing_now_str(),
    }


def _wait_for_confirmation(cfg: Dict[str, Any], client: Any, chat_id: str, task: str, reason: str, poll_interval: float) -> int:
    active_file = Path(cfg["active_confirm_file"])
    resp_file = Path(cfg["confirm_response_file"])
    if resp_file.exists():
        resp_file.unlink()

    write_json_atomic(
        active_file,
        {
            "task": task,
            "reason": reason,
            "requested_at": beijing_now_str(),
            "pid": os.getpid(),
        },
    )
    prompt = (
        f"⚠️ 【安全确认】执行任务涉及高风险操作：\n"
        f"📌 任务：{task}\n"
        f"🛡️ 风险原因：{reason}\n"
        f"请回复「@反重力礼物员 确认」后继续执行（不回复将一直等待；回复「@反重力礼物员 取消」可取消）。"
    )
    send_group_text(client, chat_id, prompt)
    try:
        while True:
            data = read_json_file(resp_file)
            if data:
                decision = str(data.get("decision", "")).lower()
                if decision == "approved":
                    resp_file.unlink(missing_ok=True)
                    print("CONFIRMED")
                    return 0
                if decision == "cancelled":
                    resp_file.unlink(missing_ok=True)
                    print("CANCELLED")
                    return 2
            time.sleep(max(0.2, poll_interval))
    finally:
        active_file.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Feishu notification CLI for Antigravity-Portfolio")
    parser.add_argument("--find-chat", metavar="NAME", help="Find chat_id by group name")
    parser.add_argument("--save-chat-id", action="store_true", help="Save found chat_id to config")
    parser.add_argument("--text", help="Send a plain text message without overwriting task state")
    parser.add_argument("--image", action="append", default=[], help="Send image file(s) directly to the group")
    parser.add_argument("--task-report", action="store_true", help="Send a general task completion report")
    parser.add_argument("--wait-confirm", action="store_true", help="Block indefinitely until owner confirms in Feishu")
    parser.add_argument("--poll-interval", type=float, default=1.0, help="Polling interval in seconds for --wait-confirm")
    parser.add_argument("--status", choices=["success", "skipped", "failed", "cancelled"], help="Task result status")
    parser.add_argument("--date", default="", help="Task date (YYYY-MM-DD, default Beijing today)")
    parser.add_argument("--source", choices=["daily", "manual"], default="daily", help="Task trigger source")
    parser.add_argument("--title", default="", help="Gift title (when status=success)")
    parser.add_argument("--category", default="", help="Gift category (when status=success)")
    parser.add_argument("--task", default="", help="General task summary")
    parser.add_argument("--summary", default="", help="General task result summary")
    parser.add_argument("--paths", default="", help="Semicolon-separated output file paths")
    parser.add_argument("--links", default="", help="Semicolon-separated URLs")
    parser.add_argument("--images", default="", help="Semicolon-separated image paths to send")
    parser.add_argument("--reason", default="", help="Skip, failure, or confirmation reason")
    parser.add_argument("--detail", default="", help="Optional extra detail")
    parser.add_argument("--dry-run", action="store_true", help="Print message without sending or saving state")
    args = parser.parse_args(argv)

    cfg = load_config()
    client = None if args.dry_run else build_lark_client(cfg)

    if args.find_chat:
        if client is None:
            client = build_lark_client(cfg)
        chat_id, name, owner_id = find_chat_by_name(client, args.find_chat)
        print(f"chat_id={chat_id} name={name} owner_id={owner_id}")
        if args.save_chat_id:
            save_config_updates({"chat_id": chat_id, "chat_name": name})
            print(f"Saved chat_id={chat_id} to config.")
        return 0

    chat_id = cfg.get("chat_id", "").strip()
    if not chat_id and not args.dry_run:
        assert client is not None
        chat_id, _, _ = find_chat_by_name(client, cfg.get("chat_name", "电子礼物"))

    if args.wait_confirm:
        assert client is not None
        return _wait_for_confirmation(
            cfg,
            client,
            chat_id,
            task=args.task.strip() or "高风险操作",
            reason=args.reason.strip() or "涉及敏感或不可逆操作",
            poll_interval=args.poll_interval,
        )

    if args.task_report:
        status = args.status or "success"
        paths = _split_semicolon_list(args.paths)
        links = _split_semicolon_list(args.links)
        images = _split_semicolon_list(args.images) + list(args.image or [])
        report_text = format_general_task_report(
            status=status,
            task=args.task.strip(),
            summary=args.summary.strip(),
            paths=paths,
            links=links,
            reason=args.reason.strip(),
        )
        if args.dry_run:
            print(report_text)
            if images:
                print("IMAGES:", "; ".join(images))
            return 0
        assert client is not None
        msg_id = send_group_text(client, chat_id, report_text)
        for img in images:
            try:
                send_group_image(client, chat_id, img)
            except PermissionError as exc:
                send_group_text(
                    client,
                    chat_id,
                    f"🖼️ 图片未直接发出（缺少飞书 im:resource 权限）：{img}\n详情：{exc}",
                )
            except Exception as exc:
                send_group_text(client, chat_id, f"⚠️ 图片发送失败（{img}）：{exc}")

        gift_count, _ = read_gift_manifest(cfg["repo_dir"])
        save_last_state(
            cfg,
            build_state_payload(
                kind="general",
                status="failed" if status == "cancelled" else status,
                date_str=args.date.strip() or beijing_today_str(),
                source="manual",
                title=args.task.strip()[:60],
                category="通用派活",
                reason=args.reason.strip(),
                detail=args.summary.strip(),
                gift_count=gift_count,
                message_id=msg_id,
            ),
        )
        print(f"OK task_report status={status} message_id={msg_id}")
        return 0

    if args.image and args.text is None and not args.status:
        if args.dry_run:
            print("IMAGES:", "; ".join(args.image))
            return 0
        assert client is not None
        for img in args.image:
            img_msg_id = send_group_image(client, chat_id, img)
            print(f"OK image={img} message_id={img_msg_id}")
        return 0

    if args.text is not None:
        if args.dry_run:
            print(args.text)
            return 0
        assert client is not None
        msg_id = send_group_text(client, chat_id, args.text)
        print(f"OK message_id={msg_id}")
        return 0

    if args.status:
        if args.status not in ("success", "skipped", "failed"):
            raise ValueError(f"--status for daily gift only supports success/skipped/failed, got {args.status}")
        date_str = args.date.strip() or beijing_today_str()
        gift_count, _ = read_gift_manifest(cfg["repo_dir"])
        msg_text = format_task_notification(
            status=args.status,
            date_str=date_str,
            source=args.source,
            title=args.title.strip(),
            category=args.category.strip(),
            reason=args.reason.strip(),
            detail=args.detail.strip(),
            gift_count=gift_count,
        )
        if args.dry_run:
            print(msg_text)
            return 0
        assert client is not None
        msg_id = send_group_text(client, chat_id, msg_text)
        state = build_state_payload(
            kind="gift",
            status=args.status,
            date_str=date_str,
            source=args.source,
            title=args.title.strip(),
            category=args.category.strip(),
            reason=args.reason.strip(),
            detail=args.detail.strip(),
            gift_count=gift_count,
            message_id=msg_id,
        )
        save_last_state(cfg, state)
        print(f"OK status={args.status} message_id={msg_id}")
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
