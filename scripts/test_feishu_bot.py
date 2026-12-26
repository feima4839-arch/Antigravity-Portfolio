"""Unit tests for feishu_bot and feishu_notify (no external network calls)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import feishu_bot  # noqa: E402
import feishu_notify  # noqa: E402


class FeishuBotTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = {
            "chat_id": "oc_target_group",
            "owner_open_id": "ou_owner_123",
            "repo_dir": str(Path(__file__).resolve().parent.parent),
            "state_file": "",
        }

    def test_parse_command_text_strips_mentions(self) -> None:
        raw = json.dumps({"text": "@_user_1  做礼物  "}, ensure_ascii=False)
        self.assertEqual(feishu_bot.parse_command_text(raw), "做礼物")

        raw2 = json.dumps({"text": "@_user_1 @_user_2 状态"}, ensure_ascii=False)
        self.assertEqual(feishu_bot.parse_command_text(raw2), "状态")

    def test_should_accept_event_owner_only(self) -> None:
        ok, _ = feishu_bot.should_accept_event(
            chat_id="oc_target_group",
            sender_open_id="ou_owner_123",
            sender_type="user",
            mentions=[object()],
            cfg=self.cfg,
        )
        self.assertTrue(ok)

        # Other user in the same group must be ignored
        ok_other, reason_other = feishu_bot.should_accept_event(
            chat_id="oc_target_group",
            sender_open_id="ou_someone_else",
            sender_type="user",
            mentions=[object()],
            cfg=self.cfg,
        )
        self.assertFalse(ok_other)
        self.assertIn("unauthorized", reason_other)

        # Non-@ message must be ignored
        ok_no_at, _ = feishu_bot.should_accept_event(
            chat_id="oc_target_group",
            sender_open_id="ou_owner_123",
            sender_type="user",
            mentions=[],
            cfg=self.cfg,
        )
        self.assertFalse(ok_no_at)

        # Wrong group must be ignored
        ok_wrong_chat, _ = feishu_bot.should_accept_event(
            chat_id="oc_other_group",
            sender_open_id="ou_owner_123",
            sender_type="user",
            mentions=[object()],
            cfg=self.cfg,
        )
        self.assertFalse(ok_wrong_chat)

    def test_format_notifications(self) -> None:
        s_msg = feishu_notify.format_task_notification(
            status="success",
            date_str="2026-12-26",
            source="daily",
            title="冬夜宿舍·岩茶工夫泡",
            category="小游戏",
            gift_count=1,
        )
        self.assertIn("2026-12-26", s_msg)
        self.assertIn("冬夜宿舍·岩茶工夫泡", s_msg)
        self.assertIn("小游戏", s_msg)

        k_msg = feishu_notify.format_task_notification(
            status="skipped",
            date_str="2026-12-26",
            source="daily",
            reason="5小时额度剩余不足25%",
            gift_count=1,
        )
        self.assertIn("已跳过", k_msg)
        self.assertIn("5小时额度剩余不足25%", k_msg)

        f_msg = feishu_notify.format_task_notification(
            status="failed",
            date_str="2026-12-26",
            source="daily",
            reason="git push 超时",
            gift_count=1,
        )
        self.assertIn("执行失败", f_msg)
        self.assertIn("git push 超时", f_msg)

    def test_format_status_reply_reads_state_and_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "last_task_state.json"
            state_path.write_text(
                json.dumps(
                    {
                        "date": "2026-12-26",
                        "status": "success",
                        "title": "冬夜宿舍·岩茶工夫泡",
                        "category": "小游戏",
                        "updated_at": "2026-12-26 23:31:00",
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            cfg = dict(self.cfg)
            cfg["state_file"] = str(state_path)
            reply = feishu_bot.format_status_reply(cfg, is_running=False)
            self.assertIn("2026-12-26", reply)
            self.assertIn("冬夜宿舍·岩茶工夫泡", reply)
            self.assertIn("礼物清单数量", reply)


if __name__ == "__main__":
    unittest.main()
