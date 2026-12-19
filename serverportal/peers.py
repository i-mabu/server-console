# ------------------
# ピア Portal 集約
# ------------------
"""設定済みピア Portal の /api/v1/summary をトークン付きで取得する。
設定に無い URL へは一切接続しない。リダイレクトは追わない
（トークンを別ホストへ送らないため）。タイムアウト必須、失敗しても
自画面は表示する。トークンは環境変数から読み、ログに出さない。"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from . import __version__


# ------------------
# リダイレクト禁止オープナー
# ------------------
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _fetch_one(peer: dict[str, Any], timeout: float) -> dict[str, Any]:
    name = str(peer.get("name", ""))
    base = str(peer.get("url", "")).rstrip("/")
    token = ""
    env_name = peer.get("token_env")
    if isinstance(env_name, str) and env_name:
        token = os.environ.get(env_name, "")
    headers = {"User-Agent": f"ServerPortal/{__version__}"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(
        base + "/api/v1/summary", headers=headers)
    started = time.time()
    try:
        with _OPENER.open(request, timeout=timeout) as resp:
            data = json.loads(resp.read(262144).decode("utf-8"))
        if not isinstance(data, dict) or "metrics" not in data:
            raise ValueError("unexpected summary shape")
        return {"name": name, "ok": True, "summary": data,
                "fetched_at": int(time.time()),
                "elapsed_ms": int((time.time() - started) * 1000)}
    except urllib.error.HTTPError as exc:
        error = f"HTTP {exc.code}"
        if exc.code in (301, 302, 303, 307, 308):
            error = "リダイレクト応答（追跡しません。URL を直接指定してください）"
        elif exc.code == 401:
            error = "認証エラー（トークンを確認してください）"
        return {"name": name, "ok": False, "error": error,
                "fetched_at": int(time.time())}
    except (urllib.error.URLError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        return {"name": name, "ok": False,
                "error": reason.__class__.__name__,
                "fetched_at": int(time.time())}


def fetch_peers(peers: list[dict[str, Any]],
                timeout: float = 3.0) -> list[dict[str, Any]]:
    if not peers:
        return []
    # ------------------
    # 並列取得（1 台の遅延で全体を待たせない）
    # ------------------
    workers = min(len(peers), 16)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda p: _fetch_one(p, timeout), peers))
