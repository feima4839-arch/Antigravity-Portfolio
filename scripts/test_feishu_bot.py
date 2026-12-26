"""Unit tests for feishu_bot v2 and feishu_notify (no external network calls)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import feishu_bot  # noqa: E402
import feishu_config  # noqa: E402
import feishu_notify  # noqa: E402


class FeishuBotV2Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = {
            "chat_id": "oc_target_group",
            "owner_open_id": "ou_owner_123",
            "repo_dir": str(Path(__file__).resolve().parent.parent),
            "state_file": "",
            "pending_confirm_file": "",
            "active_confirm_file": "",
        }

    def test_parse_command_text_strips_mentions(self) -> None:
        raw = json.dumps({"text": "@_user_1  帮我查一下今天福州天气  "}, ensure_ascii=False)
        self.assertEqual(feishu_bot.parse_command_text(raw), "帮我查一下今天福州天气")

    def test_should_accept_event_owner_only(self) -> None:
        ok, _ = feishu_bot.should_accept_event(
            chat_id="oc_target_group",
            sender_open_id="ou_owner_123",
            sender_type="user",
            mentions=[object()],
            cfg=self.cfg,
        )
        self.assertTrue(ok)

        ok_other, reason = feishu_bot.should_accept_event(
            chat_id="oc_target_group",
            sender_open_id="ou_other_999",
            sender_type="user",
            mentions=[object()],
            cfg=self.cfg,
        )
        self.assertFalse(ok_other)
        self.assertIn("unauthorized", reason)

    def test_classify_owner_command(self) -> None:
        self.assertEqual(feishu_bot.classify_owner_command("状态"), "status")
        self.assertEqual(feishu_bot.classify_owner_command("做礼物"), "make_gift")
        self.assertEqual(feishu_bot.classify_owner_command("确认"), "confirm")
        self.assertEqual(feishu_bot.classify_owner_command("继续"), "confirm")
        self.assertEqual(feishu_bot.classify_owner_command("取消"), "cancel")
        self.assertEqual(feishu_bot.classify_owner_command("帮我写一个倒计时网页"), "general_task")

    def test_detect_dangerous_operations(self) -> None:
        self.assertIn("删除文件/数据", feishu_bot.detect_dangerous_operations("帮我删除 gifts 目录下旧文件"))
        self.assertIn("付款/资金交易", feishu_bot.detect_dangerous_operations("帮我下单购买云服务器并付款"))
        self.assertIn("发送消息给第三方", feishu_bot.detect_dangerous_operations("帮我发邮件给张三汇报进度"))
        self.assertIn("修改系统设置", feishu_bot.detect_dangerous_operations("修改系统设置里的防火墙规则"))
        self.assertEqual(feishu_bot.detect_dangerous_operations("帮我总结一下今天的笔记"), [])

    def test_quota_gate_and_confirm_flow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = dict(self.cfg)
            cfg["pending_confirm_file"] = str(Path(tmp) / "pending_confirm.json")
            cfg["active_confirm_file"] = str(Path(tmp) / "active.json")
            cfg["quota_file"] = str(Path(tmp) / "quota.json")
            Path(cfg["quota_file"]).write_text(json.dumps({"five_hour_remaining_pct": 18.5}), encoding="utf-8")

            self.assertEqual(feishu_config.check_five_hour_quota(cfg), 18.5)

            replies = []
            with patch.object(feishu_bot, "reply_message_text", side_effect=lambda c, m, t, **kw: replies.append(t)):
                feishu_bot._gate_and_start_task(
                    None,
                    cfg,
                    kind="general_task",
                    task_text="帮我写一个英文单词卡片",
                    message_id="om_1",
                )
            self.assertTrue(Path(cfg["pending_confirm_file"]).is_file())
            self.assertIn("18.5%", replies[0])

            # When quota is unknown, check_five_hour_quota returns None
            Path(cfg["quota_file"]).unlink()
            with patch.dict(os.environ, {"ANTIGRAVITY_5H_QUOTA_PCT": ""}):
                self.assertIsNone(feishu_config.check_five_hour_quota(cfg))

    def test_general_task_report_format(self) -> None:
        txt = feishu_notify.format_general_task_report(
            status="success",
            task="生成岩茶海报",
            summary="已生成并提交仓库",
            paths=["D:\\feishu\\gifts\\2026-12-27-tea\\gift.html"],
            links=["https://github.com/feima4839-arch/Antigravity-Portfolio"],
        )
        self.assertIn("生成岩茶海报", txt)
        self.assertIn("D:\\feishu\\gifts\\2026-12-27-tea\\gift.html", txt)
        self.assertIn("https://github.com/feima4839-arch/Antigravity-Portfolio", txt)


if __name__ == "__main__":
    unittest.main()
