# 🤖 Discord Bot アイコンの取得とキャッシュ
"""Bot トークンはサーバー内でのみ使い、アイコン画像もサーバー側で
取得して Portal から配信する（外部アセットを読み込ませない）。
トークンの値は表示・記録しない。

取得はバックグラウンドで行い、一覧表示を待たせない。キャッシュは
一定期間で更新し、アイコン変更へ自動で追随する。
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

# 📌 定数
DISCORD_API_ME = "https://discord.com/api/v10/users/@me"
ICON_TTL_SECONDS = 6 * 3600
ICON_RETRY_SECONDS = 30 * 60
_TOKEN_KEYS = ("DISCORD_TOKEN", "BOT_TOKEN", "DISCORD_BOT_TOKEN")
_ENV_LINE_RE = re.compile(
    r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$")
_ID_RE = re.compile(r"^\d{15,20}$")
_AVATAR_RE = re.compile(r"^(a_)?[0-9a-f]{16,64}$")


# 📌 env ファイルから Bot トークンだけを読む（値は外へ出さない）
def read_bot_token(env_paths: list[str]) -> str:
    for path in env_paths:
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    match = _ENV_LINE_RE.match(line.strip())
                    if not match or match.group(1) not in _TOKEN_KEYS:
                        continue
                    value = match.group(2).strip()
                    if len(value) >= 2 and value[0] == value[-1] \
                            and value[0] in ("'", '"'):
                        value = value[1:-1]
                    if value:
                        return value
        except OSError:
            continue
    return ""


# 📌 Discord のユーザー情報から公開 CDN のアイコン URL を作る
def avatar_url(user: dict[str, Any]) -> str | None:
    user_id = str(user.get("id") or "")
    if not _ID_RE.match(user_id):
        return None
    avatar = str(user.get("avatar") or "")
    if avatar and _AVATAR_RE.match(avatar):
        ext = "gif" if avatar.startswith("a_") else "png"
        return (f"https://cdn.discordapp.com/avatars/{user_id}/"
                f"{avatar}.{ext}?size=128")
    # 💡 アイコン未設定は Discord 既定アイコン
    index = (int(user_id) >> 22) % 6
    return f"https://cdn.discordapp.com/embed/avatars/{index}.png"


# 📌 Bot 自身のユーザー情報を取得する（失敗時は例外）
def fetch_bot_user(token: str) -> dict[str, Any]:
    request = urllib.request.Request(
        DISCORD_API_ME,
        headers={
            "Authorization": f"Bot {token}",
            "User-Agent": "ServerPortal (bot icon cache)",
        })
    with urllib.request.urlopen(request, timeout=5) as response:
        payload = json.loads(
            response.read(200_000).decode("utf-8", "replace"))
    if not isinstance(payload, dict):
        raise ValueError("unexpected user payload")
    return payload


# 📌 アイコン画像の取得（公開 CDN のみ許可）
def fetch_icon_image(url: str) -> bytes:
    if not url.startswith("https://cdn.discordapp.com/"):
        raise ValueError("icon url not allowed")
    request = urllib.request.Request(
        url, headers={"User-Agent": "ServerPortal (bot icon cache)"})
    with urllib.request.urlopen(request, timeout=5) as response:
        data = response.read(2_000_000)
    if not data:
        raise ValueError("empty icon image")
    return data


# 🤖 アイコンキャッシュ（ファイル永続化＋バックグラウンド更新）
class BotIconCache:
    def __init__(self, cache_path: str,
                 fetcher: Callable[[str], dict[str, Any]] | None = None,
                 image_fetcher: Callable[[str], bytes] | None = None,
                 ttl_seconds: float = ICON_TTL_SECONDS) -> None:
        self._path = Path(cache_path) if cache_path else None
        self._fetcher = fetcher or fetch_bot_user
        self._image_fetcher = image_fetcher or fetch_icon_image
        self._ttl = ttl_seconds
        self._lock = threading.Lock()
        self._refreshing = False
        self._entries: dict[str, dict[str, Any]] = self._load()

    def _load(self) -> dict[str, dict[str, Any]]:
        if self._path is None:
            return {}
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(data, dict):
            return {}
        return {str(k): v for k, v in data.items()
                if isinstance(v, dict)}

    def _save(self) -> None:
        if self._path is None:
            return
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_name(self._path.name + ".tmp")
            tmp.write_text(json.dumps(self._entries,
                                      ensure_ascii=False),
                           encoding="utf-8")
            os.chmod(tmp, 0o644)
            os.replace(tmp, self._path)
        except OSError:
            pass

    def _icon_file(self, unit: str, ext: str) -> Path | None:
        if self._path is None:
            return None
        safe = re.sub(r"[^A-Za-z0-9._@-]", "_", unit)
        return self._path.parent / "bot-icons" / f"{safe}.{ext}"

    def icon_for(self, unit: str) -> dict[str, Any] | None:
        """キャッシュ済みアイコン（Portal 内 URL と Bot 名）を返す。"""
        with self._lock:
            entry = self._entries.get(unit)
        if not entry or not entry.get("icon_file"):
            return None
        path = self._icon_file(unit, str(entry["icon_file"]))
        if path is None or not path.is_file():
            return None
        return {"url": f"/api/v1/bots/{unit}/icon",
                "username": str(entry.get("username") or "")}

    def icon_image(self, unit: str) -> tuple[bytes, str] | None:
        """キャッシュ済みアイコン画像と Content-Type を返す。"""
        with self._lock:
            entry = self._entries.get(unit)
        if not entry or not entry.get("icon_file"):
            return None
        ext = str(entry["icon_file"])
        path = self._icon_file(unit, ext)
        if path is None:
            return None
        try:
            data = path.read_bytes()
        except OSError:
            return None
        return data, ("image/gif" if ext == "gif" else "image/png")

    def _is_stale(self, unit: str, now: float) -> bool:
        entry = self._entries.get(unit)
        if not entry:
            return True
        fetched = float(entry.get("fetched_at") or 0)
        attempted = float(entry.get("attempted_at") or 0)
        if now - fetched < self._ttl:
            return False
        # 💡 失敗直後の連続再試行を避ける
        return now - attempted >= ICON_RETRY_SECONDS or fetched == 0

    def refresh_async(self, targets: list[tuple[str, list[str]]]) -> None:
        """期限切れ分だけバックグラウンドで更新する。

        targets は (ユニット名, env ファイルパスの列)。トークンが
        読めない Bot は対象外（代替表示のまま）。
        """
        now = time.time()
        with self._lock:
            if self._refreshing:
                return
            stale = [(unit, paths) for unit, paths in targets
                     if self._is_stale(unit, now)]
            if not stale:
                return
            self._refreshing = True
        thread = threading.Thread(target=self._refresh,
                                  args=(stale,), daemon=True)
        thread.start()

    def _refresh_one(self, unit: str,
                     env_paths: list[str]) -> None:
        now = time.time()
        token = read_bot_token(env_paths)
        if not token:
            return
        try:
            user = self._fetcher(token)
            url = avatar_url(user)
            image = self._image_fetcher(url) if url else None
        except (OSError, ValueError, urllib.error.URLError):
            url = None
            image = None
            user = {}
        ext = ""
        if url and image:
            ext = "gif" if ".gif" in url else "png"
            path = self._icon_file(unit, ext)
            if path is not None:
                try:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    tmp = path.with_name(path.name + ".tmp")
                    tmp.write_bytes(image)
                    os.chmod(tmp, 0o644)
                    os.replace(tmp, path)
                except OSError:
                    ext = ""
        with self._lock:
            entry = dict(self._entries.get(unit) or {})
            entry["attempted_at"] = now
            if ext:
                entry["icon_file"] = ext
                entry["username"] = str(
                    user.get("username") or "")[:80]
                entry["fetched_at"] = now
            self._entries[unit] = entry

    def _refresh(self, targets: list[tuple[str, list[str]]]) -> None:
        try:
            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(
                    lambda item: self._refresh_one(item[0], item[1]),
                    targets))
            with self._lock:
                self._save()
        finally:
            with self._lock:
                self._refreshing = False
