"""CLI tool to query the Feishu group chat_id and send gift task notifications."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Dict

sys.path.insert(0, str(Path(__file__).resolve().parent))

from feishu_config import (  # noqa: E402
    beijing_now_str,
    beijing_today_str,
    build_lark_client,
    find_chat_by_name,
    load_config,
    read_gift_manifest,
    save_config_updates,
    save_last_state,
    send_group_text,
)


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
    """Format a clear Chinese notification message for the Feishu group."""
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
) -> Dict[str, Any]:
    """Build the JSON payload persisted to last_task_state.json."""
    return {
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Feishu notification CLI for Antigravity-Portfolio")
    parser.add_argument("--find-chat", metavar="NAME", help="Find chat_id by group name")
    parser.add_argument("--save-chat-id", action="store_true", help="Save found chat_id to config")
    parser.add_argument("--text", help="Send a plain text message without overwriting task state")
    parser.add_argument("--status", choices=["success", "skipped", "failed"], help="Task result status")
    parser.add_argument("--date", default="", help="Task date (YYYY-MM-DD, default Beijing today)")
    parser.add_argument("--source", choices=["daily", "manual"], default="daily", help="Task trigger source")
    parser.add_argument("--title", default="", help="Gift title (when status=success)")
    parser.add_argument("--category", default="", help="Gift category (when status=success)")
    parser.add_argument("--reason", default="", help="Skip or failure reason")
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

    if args.text is not None:
        if args.dry_run:
            print(args.text)
            return 0
        assert client is not None
        msg_id = send_group_text(client, chat_id, args.text)
        print(f"OK message_id={msg_id}")
        return 0

    if args.status:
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
