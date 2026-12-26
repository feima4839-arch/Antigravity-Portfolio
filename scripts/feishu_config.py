"""Configuration, official lark-oapi client, and state helpers for the Feishu gift bot."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

# Ensure Feishu OpenAPI / WebSocket and local Antigravity Language Server bypass local HTTP proxies.
_NO_PROXY_HOSTS = "open.feishu.cn,feishu.cn,.feishu.cn,localhost,127.0.0.1"
for _env_key in ("NO_PROXY", "no_proxy"):
    existing = os.environ.get(_env_key, "")
    merged = [h.strip() for h in (existing + "," + _NO_PROXY_HOSTS).split(",") if h.strip()]
    os.environ[_env_key] = ",".join(dict.fromkeys(merged))

import lark_oapi as lark
from lark_oapi.api.im.v1 import (
    CreateMessageRequest,
    CreateMessageRequestBody,
    ListChatRequest,
    ReplyMessageRequest,
    ReplyMessageRequestBody,
)

BEIJING_TZ = timezone(timedelta(hours=8))
DEFAULT_CONFIG_PATH = Path.home() / ".config" / "feishu-gift-bot" / "config.json"


def beijing_now() -> datetime:
    """Return current datetime in Asia/Shanghai (UTC+8)."""
    return datetime.now(BEIJING_TZ)


def beijing_today_str() -> str:
    """Return today's date string in YYYY-MM-DD (Asia/Shanghai)."""
    return beijing_now().strftime("%Y-%m-%d")


def beijing_now_str() -> str:
    """Return current timestamp string in Asia/Shanghai."""
    return beijing_now().strftime("%Y-%m-%d %H:%M:%S")


def get_config_path() -> Path:
    """Return the path to the out-of-repo Feishu bot configuration file."""
    override = os.environ.get("FEISHU_BOT_CONFIG", "").strip()
    return Path(override) if override else DEFAULT_CONFIG_PATH


def load_config() -> Dict[str, Any]:
    """Load Feishu bot configuration from out-of-repo JSON and environment variables."""
    cfg_path = get_config_path()
    data: Dict[str, Any] = {}
    if cfg_path.is_file():
        with cfg_path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)

    env_overrides = {
        "app_id": os.environ.get("FEISHU_APP_ID", "").strip(),
        "app_secret": os.environ.get("FEISHU_APP_SECRET", "").strip(),
        "chat_id": os.environ.get("FEISHU_CHAT_ID", "").strip(),
        "owner_open_id": os.environ.get("FEISHU_OWNER_OPEN_ID", "").strip(),
        "repo_dir": os.environ.get("FEISHU_GIFT_REPO_DIR", "").strip(),
        "project_id": os.environ.get("FEISHU_PROJECT_ID", "").strip(),
    }
    for key, val in env_overrides.items():
        if val:
            data[key] = val

    base_dir = cfg_path.parent if cfg_path.parent else DEFAULT_CONFIG_PATH.parent
    data.setdefault("repo_dir", str(Path(__file__).resolve().parent.parent))
    data.setdefault("chat_name", "电子礼物")
    data.setdefault("state_file", str(base_dir / "last_task_state.json"))
    data.setdefault("log_file", str(base_dir / "bot.log"))
    data.setdefault("pid_file", str(base_dir / "bot.pid"))

    if not data.get("app_id") or not data.get("app_secret"):
        raise RuntimeError(
            f"Missing Feishu credentials. Configure {cfg_path} or set FEISHU_APP_ID / FEISHU_APP_SECRET."
        )
    return data


def save_config_updates(updates: Dict[str, Any]) -> Path:
    """Persist non-secret updates back to the out-of-repo config file."""
    cfg_path = get_config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    current: Dict[str, Any] = {}
    if cfg_path.is_file():
        with cfg_path.open("r", encoding="utf-8") as fh:
            current = json.load(fh)
    current.update(updates)
    tmp_path = cfg_path.with_suffix(".json.tmp")
    with tmp_path.open("w", encoding="utf-8") as fh:
        json.dump(current, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp_path, cfg_path)
    return cfg_path


def build_lark_client(cfg: Dict[str, Any]) -> lark.Client:
    """Build an official lark_oapi API client."""
    return (
        lark.Client.builder()
        .app_id(cfg["app_id"])
        .app_secret(cfg["app_secret"])
        .log_level(lark.LogLevel.INFO)
        .build()
    )


def find_chat_by_name(client: lark.Client, chat_name: str) -> Tuple[str, str, str]:
    """Find a group chat by exact or substring name using official im.v1.chat.list."""
    page_token: Optional[str] = None
    candidates = []
    while True:
        builder = ListChatRequest.builder().page_size(50)
        if page_token:
            builder = builder.page_token(page_token)
        resp = client.im.v1.chat.list(builder.build())
        if not resp.success():
            raise RuntimeError(f"im.v1.chat.list failed: code={resp.code}, msg={resp.msg}")
        items = resp.data.items or []
        for item in items:
            name = item.name or ""
            if name == chat_name:
                return item.chat_id, name, item.owner_id or ""
            if chat_name in name:
                candidates.append((item.chat_id, name, item.owner_id or ""))
        if not resp.data.has_more or not resp.data.page_token:
            break
        page_token = resp.data.page_token

    if candidates:
        return candidates[0]
    raise RuntimeError(f"Chat '{chat_name}' not found among bot's joined groups.")


def send_group_text(client: lark.Client, chat_id: str, text: str) -> str:
    """Send a plain text message to a Feishu group via official im.v1.message.create."""
    req = (
        CreateMessageRequest.builder()
        .receive_id_type("chat_id")
        .request_body(
            CreateMessageRequestBody.builder()
            .receive_id(chat_id)
            .msg_type("text")
            .content(json.dumps({"text": text}, ensure_ascii=False))
            .build()
        )
        .build()
    )
    resp = client.im.v1.message.create(req)
    if not resp.success():
        raise RuntimeError(f"im.v1.message.create failed: code={resp.code}, msg={resp.msg}")
    return resp.data.message_id if resp.data else ""


def reply_message_text(
    client: lark.Client,
    message_id: str,
    text: str,
    fallback_chat_id: str = "",
) -> str:
    """Reply to a specific Feishu message, falling back to group send if needed."""
    req = (
        ReplyMessageRequest.builder()
        .message_id(message_id)
        .request_body(
            ReplyMessageRequestBody.builder()
            .msg_type("text")
            .content(json.dumps({"text": text}, ensure_ascii=False))
            .build()
        )
        .build()
    )
    resp = client.im.v1.message.reply(req)
    if resp.success():
        return resp.data.message_id if resp.data else ""
    if fallback_chat_id:
        return send_group_text(client, fallback_chat_id, text)
    raise RuntimeError(f"im.v1.message.reply failed: code={resp.code}, msg={resp.msg}")


def read_gift_manifest(repo_dir: str | Path) -> Tuple[int, Optional[Dict[str, Any]]]:
    """Read gifts/index.json and return (total_count, latest_gift_dict)."""
    index_path = Path(repo_dir) / "gifts" / "index.json"
    if not index_path.is_file():
        return 0, None
    with index_path.open("r", encoding="utf-8") as fh:
        items = json.load(fh)
    if not isinstance(items, list):
        return 0, None
    latest = items[-1] if items else None
    return len(items), latest


def load_last_state(cfg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Load the latest task state JSON from disk."""
    state_path = Path(cfg["state_file"])
    if not state_path.is_file():
        return None
    try:
        with state_path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def save_last_state(cfg: Dict[str, Any], state: Dict[str, Any]) -> Path:
    """Atomically write the latest task state JSON to disk."""
    state_path = Path(cfg["state_file"])
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_path.with_suffix(".json.tmp")
    with tmp_path.open("w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp_path, state_path)
    return state_path
