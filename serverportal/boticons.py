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


# 🎨 Discord Bot 以外の項目向け組み込みアイコン（SVG を Portal から配信）
# 💡 外部アセットは読み込まず、内容に合わせた図柄をその場で生成する
_BUILTIN_ICONS: tuple[tuple[str, str, str, str], ...] = (
    # 💡 (判定文字列, グラデーション開始, 終了, 図柄)
    ("serverportal", "#4f46e5", "#0d9488",
     '<path d="M38 104V64a26 26 0 0 1 52 0v40"/>'
     '<path d="M50 104V68a14 14 0 0 1 28 0v36"/>'
     '<path d="M28 104h72"/><circle cx="64" cy="84" r="3.5" '
     'fill="#fff" stroke="none"/>'),
    ("serverguard", "#0f766e", "#164e63",
     '<path d="M64 22l32 12v28c0 22-14 36-32 44'
     'C46 98 32 84 32 62V34z"/><path d="M50 64l10 10 18-20"/>'),
    ("tailscale", "#111827", "#475569",
     '<path d="M40 44l34 18 14-28M74 62l16 30M40 44l8 42 42 6"/>'
     '<circle cx="40" cy="44" r="8" fill="#fff" stroke="none"/>'
     '<circle cx="88" cy="34" r="8" fill="#fff" stroke="none"/>'
     '<circle cx="74" cy="62" r="8" fill="#fff" stroke="none"/>'
     '<circle cx="48" cy="86" r="8" fill="#fff" stroke="none"/>'
     '<circle cx="90" cy="92" r="8" fill="#fff" stroke="none"/>'),
    ("docker", "#0369a1", "#155e75",
     '<rect x="30" y="62" width="20" height="18" rx="3"/>'
     '<rect x="54" y="62" width="20" height="18" rx="3"/>'
     '<rect x="78" y="62" width="20" height="18" rx="3"/>'
     '<rect x="42" y="40" width="20" height="18" rx="3"/>'
     '<rect x="66" y="40" width="20" height="18" rx="3"/>'
     '<path d="M26 96c10 8 22 8 32 0s22-8 32 0 10 6 14 2"/>'),
    ("fail2ban", "#b91c1c", "#7f1d1d",
     '<rect x="42" y="58" width="44" height="38" rx="8"/>'
     '<path d="M52 58V46a12 12 0 0 1 24 0v12"/>'
     '<circle cx="64" cy="74" r="5" fill="#fff" stroke="none"/>'
     '<path d="M64 79v8"/>'),
    ("atlas", "#172554", "#7c2d12",
     '<path d="M24 84h18l8-34 12 52 10-34 6 16h26"/>'
     '<circle cx="92" cy="36" r="10"/>'
     '<path d="M92 46v14M84 54l8 8 8-8"/>'),
    ("whisper", "#6d28d9", "#312e81",
     '<path d="M32 54v20M46 42v44M60 30v68M74 46v36'
     'M88 36v56M100 52v24"/>'),
    ("voicevox", "#db2777", "#831843",
     '<path d="M34 56v16h14l24 20V36L48 56z"/>'
     '<path d="M84 50a20 20 0 0 1 0 28M94 40a34 34 0 0 1 0 48"/>'),
    ("llama", "#b45309", "#78350f",
     '<path d="M46 44l-8-20M82 44l8-20"/>'
     '<rect x="42" y="38" width="44" height="58" rx="20"/>'
     '<circle cx="56" cy="64" r="3.5" fill="#fff" stroke="none"/>'
     '<circle cx="72" cy="64" r="3.5" fill="#fff" stroke="none"/>'
     '<path d="M56 84h16M64 76v8"/>'),
    ("trasyi", "#15803d", "#14532d",
     '<rect x="36" y="28" width="56" height="58" rx="14"/>'
     '<path d="M36 58h56M50 86l-10 16M78 86l10 16"/>'
     '<circle cx="52" cy="72" r="4" fill="#fff" stroke="none"/>'
     '<circle cx="76" cy="72" r="4" fill="#fff" stroke="none"/>'),
)
_GENERIC_HUES = ("#4f46e5", "#0f766e", "#b45309", "#be185d",
                 "#0369a1", "#6d28d9")


# 🎨 ユニット名から組み込みアイコンの種類を決める
def builtin_icon_kind(unit: str) -> str:
    lowered = unit.lower()
    for keyword, _start, _end, _glyph in _BUILTIN_ICONS:
        if keyword in lowered:
            return keyword
    return "generic"


# 🎨 組み込みアイコン SVG を生成する
def builtin_icon_svg(unit: str) -> bytes:
    lowered = unit.lower()
    for keyword, start, end, glyph in _BUILTIN_ICONS:
        if keyword in lowered:
            break
    else:
        start = _GENERIC_HUES[sum(lowered.encode()) % len(_GENERIC_HUES)]
        end = "#1e293b"
        glyph = ('<path d="M64 30v10"/>'
                 '<circle cx="64" cy="24" r="5" fill="#fff" '
                 'stroke="none"/>'
                 '<rect x="36" y="42" width="56" height="46" rx="14"/>'
                 '<circle cx="54" cy="62" r="4" fill="#fff" '
                 'stroke="none"/>'
                 '<circle cx="74" cy="62" r="4" fill="#fff" '
                 'stroke="none"/>'
                 '<path d="M52 78h24"/>')
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">'
        '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{start}"/>'
        f'<stop offset="1" stop-color="{end}"/>'
        '</linearGradient></defs>'
        '<rect width="128" height="128" fill="url(#g)"/>'
        '<g fill="none" stroke="#fff" stroke-width="7" '
        'stroke-linecap="round" stroke-linejoin="round">'
        f'{glyph}</g></svg>')
    return svg.encode("utf-8")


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

    def icon_for(self, unit: str) -> dict[str, Any]:
        """アイコン（Portal 内 URL と Bot 名）を返す。

        Discord アイコンが未取得の項目は組み込みアイコンを出す。
        """
        with self._lock:
            entry = self._entries.get(unit)
        if entry and entry.get("icon_file"):
            path = self._icon_file(unit, str(entry["icon_file"]))
            if path is not None and path.is_file():
                return {"url": f"/api/v1/bots/{unit}/icon",
                        "username": str(entry.get("username") or "")}
        return {"url": f"/api/v1/bots/{unit}/icon",
                "username": "", "builtin": True}

    def icon_image(self, unit: str) -> tuple[bytes, str]:
        """アイコン画像と Content-Type を返す（組み込み含む）。"""
        with self._lock:
            entry = self._entries.get(unit)
        if not entry or not entry.get("icon_file"):
            return builtin_icon_svg(unit), "image/svg+xml"
        ext = str(entry["icon_file"])
        path = self._icon_file(unit, ext)
        if path is None:
            return builtin_icon_svg(unit), "image/svg+xml"
        try:
            data = path.read_bytes()
        except OSError:
            return builtin_icon_svg(unit), "image/svg+xml"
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
