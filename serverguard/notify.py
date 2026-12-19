# ------------------
# Webhook 通知
# ------------------
"""generic JSON / Discord / Slack 形式の Webhook 通知。
URL は環境変数参照を推奨し、URL 自体をログ・状態・エラーに出さない。
通知失敗で本体を落とさない。"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from . import __version__


# ------------------
# リダイレクト禁止オープナー
# ------------------
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _resolve_url(note: dict[str, Any]) -> str | None:
    env_name = note.get("url_env")
    if isinstance(env_name, str) and env_name:
        value = os.environ.get(env_name)
        return value if value else None
    url = note.get("url")
    return url if isinstance(url, str) and url else None


def _payload(note_type: str, event: dict[str, Any]) -> dict[str, Any]:
    title = {
        "failure": "障害を検知しました",
        "recovery": "復旧しました",
        "action": "対処を実行しました",
        "test": "テスト通知です（設定確認）",
        "state_recovered": "状態ファイルを復旧しました",
    }.get(str(event.get("event")), "ServerGuard 通知")
    text = (f"[ServerGuard] {title}: {event.get('check', '')} "
            f"- {event.get('detail', '')}")
    if note_type == "discord":
        return {"content": text[:1900]}
    if note_type == "slack":
        return {"text": text[:3000]}
    return {"source": "serverguard", "title": title, "event": event}


def send_notifications(notifications: list[dict[str, Any]],
                       event: dict[str, Any]) -> list[str]:
    messages: list[str] = []
    event_name = str(event.get("event", ""))
    for note in notifications:
        events = note.get("events", ["failure", "recovery", "action"])
        if event_name not in events:
            continue
        url = _resolve_url(note)
        if not url:
            messages.append("通知先 URL が未設定のため通知をスキップしました"
                            "（環境変数を確認してください）")
            continue
        body = json.dumps(_payload(str(note["type"]), event)).encode("utf-8")
        request = urllib.request.Request(
            url, data=body, method="POST",
            headers={"Content-Type": "application/json",
                     "User-Agent": f"ServerGuard/{__version__}"})
        timeout = float(note.get("timeout_seconds", 10))
        try:
            with _OPENER.open(request, timeout=timeout) as resp:
                resp.read(4096)
            messages.append(f"{note['type']} へ通知しました")
        except urllib.error.HTTPError as exc:
            hint = "（リダイレクトは追跡しません）" \
                if exc.code in (301, 302, 303, 307, 308) else ""
            messages.append(
                f"{note['type']} への通知に失敗しました"
                f"（HTTP {exc.code}{hint}）。監視は継続します")
        except (urllib.error.URLError, OSError) as exc:
            messages.append(
                f"{note['type']} への通知に失敗しました"
                f"（{exc.__class__.__name__}）。監視は継続します")
    return messages


def send_test_notifications(
        notifications: list[dict[str, Any]]) -> list[str]:
    """設定済み通知先すべてへテスト通知を送る（events 設定は無視）。"""
    forced = []
    for note in notifications:
        copied = dict(note)
        copied["events"] = ["test"]
        forced.append(copied)
    event = {"event": "test", "check": "-",
             "detail": "test-notification コマンドから送信しました"}
    return send_notifications(forced, event)
