# 🔐 認証
"""PBKDF2 パスワードハッシュ、セッション、CSRF、ログイン試行制限、
API トークン照合。秘密値はログに出さない。"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import threading
import time
from typing import Any

ITERATIONS = 600_000


# 🔐 パスワードハッシュ
def hash_password(password: str, iterations: int = ITERATIONS) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                 salt, iterations)
    return "pbkdf2_sha256${}${}${}".format(
        iterations,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"))


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iter_text, salt_b64, digest_b64 = stored.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_text)
        if not 1 <= iterations <= 2_000_000:
            return False
        salt = base64.b64decode(salt_b64, validate=True)
        expected = base64.b64decode(digest_b64, validate=True)
        if len(salt) < 8 or len(expected) < 16:
            return False
    except (ValueError, TypeError):
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                 salt, iterations)
    return hmac.compare_digest(actual, expected)


def verify_api_token(provided: str, cfg: dict[str, Any]) -> bool:
    env_name = cfg.get("api_token_env", "")
    if not provided or not env_name:
        return False
    expected = os.environ.get(str(env_name), "")
    if not expected:
        return False
    return hmac.compare_digest(provided, expected)


# 📌 セッション管理
class SessionStore:
    """メモリ内セッション。プロセス再起動で全セッションが切れる。"""

    def __init__(self, ttl_seconds: float) -> None:
        self._ttl = ttl_seconds
        self._sessions: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def _prune_locked(self) -> None:
        now = time.time()
        expired = [t for t, v in self._sessions.items()
                   if v["expires_at"] < now]
        for token in expired:
            del self._sessions[token]
        # 📌 上限超過時は古いものから破棄
        while len(self._sessions) >= 1000:
            oldest = min(self._sessions,
                         key=lambda t: self._sessions[t]["expires_at"])
            del self._sessions[oldest]

    def create(self) -> tuple[str, str]:
        token = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(32)
        with self._lock:
            self._prune_locked()
            self._sessions[token] = {
                "csrf": csrf,
                "expires_at": time.time() + self._ttl,
                # 🔐 再認証の有効期限（未実施は None）
                "reauth_until": None,
            }
        return token, csrf

    def mark_reauth(self, token: str | None,
                    ttl_seconds: float = 300) -> float | None:
        """セッションに再認証の有効期限を記録し、その期限を返す。"""
        if not token:
            return None
        until = time.time() + ttl_seconds
        with self._lock:
            session = self._sessions.get(token)
            if session is None \
                    or session["expires_at"] < time.time():
                self._sessions.pop(token, None)
                return None
            session["reauth_until"] = until
            return until

    def get(self, token: str | None) -> dict[str, Any] | None:
        if not token:
            return None
        with self._lock:
            session = self._sessions.get(token)
            if session is None:
                return None
            if session["expires_at"] < time.time():
                del self._sessions[token]
                return None
            return dict(session)

    def destroy(self, token: str | None) -> None:
        if not token:
            return
        with self._lock:
            self._sessions.pop(token, None)


# 📝 ログイン試行制限
class LoginLimiter:
    """IP ごとの失敗回数制限（既定: 5 分間に 5 回まで）。"""

    def __init__(self, max_attempts: int = 5,
                 window_seconds: float = 300) -> None:
        self._max = max_attempts
        self._window = window_seconds
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def is_blocked(self, key: str) -> bool:
        now = time.time()
        with self._lock:
            recent = [t for t in self._failures.get(key, [])
                      if now - t < self._window]
            self._failures[key] = recent
            return len(recent) >= self._max

    def record_failure(self, key: str) -> None:
        now = time.time()
        with self._lock:
            # 📌 古いキーと上限超過分を掃除
            stale = [k for k, v in self._failures.items()
                     if not v or now - v[-1] >= self._window]
            for k in stale:
                del self._failures[k]
            while len(self._failures) >= 10000 and key not in self._failures:
                self._failures.pop(next(iter(self._failures)))
            recent = [t for t in self._failures.get(key, [])
                      if now - t < self._window]
            recent.append(now)
            self._failures[key] = recent

    def record_success(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)
