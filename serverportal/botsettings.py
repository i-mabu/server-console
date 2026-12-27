# 📌 Bot 設定の読み書き（ホワイトリスト方式）
"""各 Bot の実ストア／env に存在する設定だけを対象にする。

秘密情報（トークン・Webhook・env の秘密値）は表示も編集もしない。
書き換え前にバックアップを取り、保存→対象だけ再起動→反映確認を
1 セットで行い、確認に失敗したらバックアップへ戻す。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .bots import pm2_processes, unit_detail

# 📌 検証用パターン
_ID_RE = re.compile(r"^\d{15,20}$")
_FLAG_VALUES = ("", "on", "off", "true", "false", "1", "0",
                "yes", "no")


class SettingsError(Exception):
    """設定の読み書きで利用者へ返せるエラー。"""


# 📌 フィールド定義ヘルパー
def _f(key: str, label: str, type_: str, source: str,
       editable: bool = True, note: str = "",
       group: str = "") -> dict[str, Any]:
    return {"key": key, "label": label, "type": type_,
            "source": source, "editable": editable, "note": note,
            "group": group}


# 📌 影縫ログ種別の表示名（kagenui.saba の選択肢と合わせる）
LOG_KIND_LABELS = {
    "message_edit": "メッセージ編集",
    "message_delete": "メッセージ削除",
    "member_join": "メンバー参加",
    "member_leave": "メンバー退出",
    "role_update": "ロール変更",
    "autorole_refused": "自動ロール付与の拒否",
    "voice": "VCログ（共通）",
    "voice_join": "VCログ（全体・入室のみ）",
    "voice_leave": "VCログ（全体・退出のみ）",
    "voice_move": "VC移動",
    "voice_category": "VCカテゴリー別",
    "voice_category_join": "VCカテゴリー別（入室）",
    "voice_category_leave": "VCカテゴリー別（退出）",
    "voice_channel": "VCチャンネル別",
    "thread": "スレッド作成（全体）",
    "thread_category": "スレッド作成（カテゴリー別）",
    "invite_join": "招待経由の参加",
    "invite_leave": "招待経由の退出",
    "invite_create": "招待リンク作成",
    "blacklist_add": "ブラックリスト追加",
    "blacklist_remove": "ブラックリスト解除",
    "sticky_set": "固定メッセージ設定",
    "sticky_remove": "固定メッセージ解除",
}
# 💡 対象IDなしで設定できる基本種別（未設定一覧の対象）
LOG_BASE_KINDS = (
    "message_edit", "message_delete", "member_join", "member_leave",
    "role_update", "autorole_refused", "voice", "voice_join",
    "voice_leave", "thread", "invite_join", "invite_leave",
    "invite_create", "blacklist_add", "blacklist_remove",
    "sticky_set", "sticky_remove",
)
# 📌 ログ設定のグループ（表示と一括操作の単位）
LOG_GROUPS = (
    ("basic", "基本種別"),
    ("thread_category", "スレッド作成（カテゴリー別）"),
    ("voice_category_join", "VCカテゴリー別（入室）"),
    ("voice_category_leave", "VCカテゴリー別（退出）"),
    ("voice_category", "VCカテゴリー別（共通）"),
    ("voice_channel", "VCチャンネル別"),
    ("other", "その他・旧形式"),
)


# 📌 ログ設定キーのグループ判定
def log_group_of(key: str) -> str:
    prefix = key.split(":", 1)[0]
    if ":" in key and prefix in dict(LOG_GROUPS):
        return prefix
    if ":" not in key and not key.endswith("_target"):
        return "basic"
    return "other"


# 📌 ログ設定の要約（件数・宛先別件数・未設定の基本種別）
def log_channels_summary(value: Any) -> dict[str, Any]:
    channels = value if isinstance(value, dict) else {}
    groups = []
    for group_key, label in LOG_GROUPS:
        keys = sorted(k for k in channels
                      if log_group_of(str(k)) == group_key)
        if keys:
            groups.append({"key": group_key, "label": label,
                           "count": len(keys), "keys": keys})
    destinations: dict[str, int] = {}
    for item in channels.values():
        destinations[str(item)] = destinations.get(str(item), 0) + 1
    unset = [kind for kind in LOG_BASE_KINDS if kind not in channels]
    return {
        "total": len(channels),
        "groups": groups,
        "destinations": [
            {"id": dest, "count": count}
            for dest, count in sorted(
                destinations.items(), key=lambda pair: -pair[1])],
        "unset": unset,
        "unset_labels": [LOG_KIND_LABELS[kind] for kind in unset],
        "labels": LOG_KIND_LABELS,
    }


# 📌 一時VC設定の項目（影縫と身内/公開鯖Botで共通）
def _vc_lobby_fields() -> list[dict[str, Any]]:
    return [
        _f("vc_lobbies", "一時VCロビー（ロビーVC→生成設定）",
           "vc_lobbies", "store",
           note="生成先カテゴリーIDは空欄も可。"
                "行を削除するとそのロビーは未設定になります",
           group="一時VC"),
        _f("vc_temp_channels", "生成中の一時VC件数",
           "readonly_count", "store", editable=False,
           note="生成状態のため表示のみ", group="一時VC"),
    ]


# 📌 一時VC設定の表示用正規化（未変更でも差分扱いにならない形へ）
def normalize_vc_lobbies(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    result: dict[str, Any] = {}
    for key in sorted(value, key=lambda item: str(item)):
        item = value[key]
        if not isinstance(item, dict):
            item = {}
        mode = str(item.get("mode") or "username").strip()
        result[str(key).strip()] = {
            "category_id": str(item.get("category_id") or "").strip(),
            "mode": mode if mode in ("username", "numbered")
            else "username",
            "base": str(item.get("base") or "").strip(),
        }
    return result


# 📌 Bot 別プロファイル（実ストア・実 env に存在する項目だけ）
def profile_for(unit: str) -> dict[str, Any] | None:
    if unit == "nightcalm-sabalang@seito.service":
        return {"kind": "sabalang", "fields": [
            _f("recruit_routes", "募集ルート（ジャンル→チャンネル）",
               "dict_route", "store"),
            _f("ticket_category", "チケットカテゴリーID", "id", "store"),
            _f("ticket_staff_role", "チケット担当ロールID", "id", "store"),
            _f("tsuki_category", "月カテゴリーID", "id", "store"),
            _f("tsuki_staff_role", "月担当ロールID", "id", "store"),
            _f("role_panels", "ロールパネル", "readonly_count", "store",
               editable=False, note="Discord上の操作で管理"),
            _f("recruits", "募集中の投稿", "readonly_count", "store",
               editable=False),
            _f("staff_roles", "役職連動（staff roles・共有）",
               "dict_id", "shared", editable=False,
               note="5体共有のため表示のみ"),
            _f("blacklist", "ブラックリスト（共有）", "readonly_list",
               "shared_blacklist", editable=False),
        ]}
    if unit == "nightcalm-sabalang@kagenui.service":
        return {"kind": "sabalang", "fields": [
            _f("log_channels", "ログ送信先（種別別・カテゴリー別）",
               "log_channels", "store",
               note="グループ単位・選択範囲へ一括適用できます。"
                    "行を削除するとその種別は未設定（送信なし）"
                    "になります",
               group="ログ"),
            _f("welcome_channel_id", "入室通知チャンネルID", "id",
               "store"),
            _f("welcome_message", "入室メッセージ", "text", "store"),
            _f("goodbye_channel_id", "退室通知チャンネルID", "id",
               "store"),
            _f("goodbye_message", "退室メッセージ", "text", "store"),
            _f("autorole_user_role_id", "自動付与ロール（ユーザー）",
               "id", "store"),
            _f("autorole_bot_role_id", "自動付与ロール（Bot）", "id",
               "store"),
            _f("sticky_messages", "固定メッセージ", "readonly_count",
               "store", editable=False,
               note="本文記録は影縫に有効/無効設定がなく常時記録"),
        ] + _vc_lobby_fields()}
    if unit == "nightcalm-sabalang@tsuyu.service":
        return {"kind": "sabalang", "fields": [
            _f("notify_channel_id", "問い合わせ通知先チャンネルID"
               "（ストア側）", "id", "store",
               note="env NIGHTCALM_TSUYU_NOTIFY_CHANNEL_ID が"
                    "設定されていればそちらが優先"),
            _f("application_cursor", "サイト連携: 申請カーソル",
               "readonly", "store", editable=False),
            _f("contact_cursor", "サイト連携: 問い合わせカーソル",
               "readonly", "store", editable=False),
            _f("poll_failures", "サイト連携: 連続失敗回数",
               "readonly", "store", editable=False),
        ]}
    if unit in ("nightcalm-sabalang@kotonoha.service",
                "nightcalm-sabalang@tsumugikoto.service"):
        return {"kind": "sabalang", "fields": [
            _f("ra_enabled", "読み上げ有効（-1=既定 / 0=無効 / 1=有効）",
               "number", "store"),
            _f("ra_channel", "読み上げ対象チャンネルID", "id", "store"),
            _f("ra_speaker", "話者ID（-1=既定）", "number", "store"),
            _f("ra_speed", "話速（-1=既定）", "number", "store"),
            _f("ra_volume", "音量（-1=既定）", "number", "store"),
            _f("ra_dictionary", "辞書（単語→読み）", "dict_text",
               "store"),
            _f("transcribe_channel", "文字起こし投稿先チャンネルID",
               "id", "store"),
            _f("transcribe_requested", "文字起こし実行中",
               "readonly", "store", editable=False,
               note="実行状態のため表示のみ"),
        ]}
    if unit in ("mafu-bot.service", "himitsu-bot.service",
                "mabusaba-bot.service", "strelitzia-bot.service",
                "ryuseigun-bot.service", "shumi-bot.service"):
        return {"kind": "sabalang", "fields": [
            _f("LOG_CHANNEL_ID", "ログチャンネルID", "id", "env",
               group="ログ"),
            _f("VC_NOTICE_CHANNEL_ID", "VC通知チャンネルID", "id",
               "env", group="ログ"),
            _f("LOG_MESSAGE_CONTENT", "本文記録 有効/無効", "flag",
               "env", note="空欄=ログ非公開なら既定ON",
               group="ログ"),
            _f("XP_ENABLED", "XP 有効/無効", "flag", "env",
               group="機能スイッチ"),
            _f("MODERATION_ENABLED", "モデレーション有効/無効",
               "flag", "env", group="機能スイッチ"),
            _f("STICKY_ENABLED", "固定ボードのスティッキー有効/無効",
               "flag", "env", group="機能スイッチ"),
            _f("VC_TIME_ENABLED", "VC時間記録 有効/無効", "flag",
               "env", group="機能スイッチ"),
            _f("WELCOME_CHANNEL_ID", "ようこそチャンネルID", "id",
               "env", group="チャンネル"),
            _f("PANEL_CHANNEL_ID", "パネル投稿チャンネルID", "id",
               "env", group="チャンネル"),
            _f("welcome_enabled", "ようこそメッセージ有効",
               "bool", "store", group="ようこそ・自動付与"),
            _f("welcome_message", "ようこそメッセージ本文", "text",
               "store", group="ようこそ・自動付与"),
            _f("autorole_ids", "自動付与ロールID（カンマ区切り）",
               "id_list", "store", group="ようこそ・自動付与"),
            _f("board_welcome_channel", "固定ボード: ようこそ"
               "チャンネルID", "id", "store", group="固定ボード"),
            _f("board_rules_channel", "固定ボード: ルール"
               "チャンネルID", "id", "store", group="固定ボード"),
            _f("board_intro_channel", "固定ボード: 自己紹介"
               "チャンネルID", "id", "store", group="固定ボード"),
            _f("board_roles_channel", "固定ボード: ロール"
               "チャンネルID", "id", "store", group="固定ボード"),
            _f("panel_channel_id", "ロールパネル チャンネルID",
               "id", "store", group="固定ボード"),
        ] + _vc_lobby_fields()}
    if unit == "sabanpu.service":
        return {"kind": "sabanpu", "fields": []}
    if unit == "atlas-shadow.service":
        return {"kind": "readonly_env", "fields": [
            _f("ATLAS_DELIVERY_MODE", "配信モード（dry-run等）",
               "readonly", "env", editable=False,
               note="誤配信防止のため表示のみ"),
            _f("ATLAS_HOST", "待ち受けホスト", "readonly", "env",
               editable=False),
            _f("ATLAS_PORT", "待ち受けポート", "readonly", "env",
               editable=False),
            _f("ATLAS_RETENTION_RAW_DAYS", "生データ保持日数",
               "readonly", "env", editable=False),
            _f("ATLAS_SOURCES", "取得ソース", "readonly", "env",
               editable=False),
        ]}
    if unit == "nightcalm-whisper.service":
        return {"kind": "readonly_note", "fields": [],
                "note": "whisper はユニット引数（モデル・ポート）で"
                        "設定されており、操作は再起動までです。"}
    # 💡 pm2 卒業後の systemd 版も同じ env 項目を対象にする
    unit_env_profiles = {
        "invite-tracker-bot.service": "invite-tracker-bot",
        "suzushiro.service": "suzushiro",
        "logbot.service": "logbot",
        "lolbot.service": "lolbot",
        "voicevox-engine.service": "voicevox",
    }
    if unit in unit_env_profiles:
        profile = pm2_profile_for(unit_env_profiles[unit])
        if profile is not None:
            return {"kind": "unit_env", "fields": profile["fields"],
                    "note": profile.get("note", "")}
    if unit == "llama-server.service":
        return {"kind": "readonly_note", "fields": [],
                "note": "llama.cpp はユニット引数（モデル・ポート）で"
                        "設定されており、操作は再起動までです。"}
    return None


# 📌 pm2 Bot 別プロファイル（env の非秘密項目だけ）
def pm2_profile_for(name: str) -> dict[str, Any] | None:
    profiles = {
        "invite-tracker-bot": [
            _f("GUILD_MEMBERS_INTENT", "メンバーIntent有効/無効",
               "flag", "env")],
        "suzushiro": [
            _f("SUZUSHIRO_DISPLAY_NAME", "表示名", "text", "env"),
            _f("ENABLE_MESSAGE_CONTENT_INTENT",
               "本文Intent有効/無効", "flag", "env"),
            _f("COMMAND_CHANNELS_OMIKUJI", "おみくじ許可チャンネル",
               "id_list", "env"),
            _f("COMMAND_CHANNELS_TODAY", "today許可チャンネル",
               "id_list", "env"),
            _f("COMMAND_CHANNELS_RANDOM", "random許可チャンネル",
               "id_list", "env"),
            _f("COMMAND_CHANNELS_FRAME", "frame許可チャンネル",
               "id_list", "env"),
            _f("DEFAULT_COMMAND_CHANNELS", "既定許可チャンネル",
               "id_list", "env")],
        "logbot": [
            _f("LOG_LEVEL", "ログレベル", "text", "env"),
            _f("WATCHING_TEXT", "視聴中ステータス", "text", "env"),
            _f("LOG_MESSAGE_CONTENT", "本文記録 有効/無効", "flag",
               "env"),
            _f("ENABLE_GUILD_MEMBERS_INTENT",
               "メンバーIntent有効/無効", "flag", "env"),
            _f("LOG_RETENTION_DAYS", "ログ保持日数", "number", "env")],
        "lolbot": [],
        "voicevox": [],
    }
    if name not in profiles:
        return None
    note = ""
    if name == "lolbot":
        note = ("lolbot の env にはトークンしかないため、"
                "設定編集はできません（状態・ログ・操作のみ）。")
    if name == "voicevox":
        note = "VOICEVOX は設定ファイルを持たず、操作は再起動までです。"
    return {"kind": "pm2_env", "fields": profiles[name], "note": note}


# 📌 env ファイルの読み書き（対象キーだけ）
def read_env(path: str) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        for line in Path(path).read_text(
                encoding="utf-8", errors="replace").splitlines():
            match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$",
                             line.strip())
            if match:
                values[match.group(1)] = match.group(2).strip().strip(
                    "\"'")
    except OSError:
        pass
    return values


def write_env(path: str, changes: dict[str, str]) -> None:
    lines = Path(path).read_text(
        encoding="utf-8", errors="replace").splitlines()
    remaining = dict(changes)
    out = []
    for line in lines:
        match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=", line.strip())
        if match and match.group(1) in remaining:
            key = match.group(1)
            out.append(f"{key}={remaining.pop(key)}")
        else:
            out.append(line)
    for key, value in remaining.items():
        out.append(f"{key}={value}")
    # 💡 置き換えではなく上書きする。所有者・権限を保ち、
    # 非 root 実行でも Bot 側が読めなくならないようにする
    with open(path, "r+", encoding="utf-8") as fh:
        fh.seek(0)
        fh.write("\n".join(out) + "\n")
        fh.truncate()


# 📌 SabaLang ストアの読み書き
def _store_connect(path: str, readonly: bool = False) -> sqlite3.Connection:
    if readonly:
        return sqlite3.connect(f"file:{path}?mode=ro", uri=True,
                               timeout=10)
    return sqlite3.connect(path, timeout=10)


def store_get(path: str, scope: str, scope_id: str,
              field: str) -> Any:
    try:
        con = _store_connect(path, readonly=True)
        try:
            row = con.execute(
                "SELECT value FROM sabalang_store WHERE scope=? "
                "AND scope_id=? AND field=?",
                (scope, scope_id, field)).fetchone()
        finally:
            con.close()
    except sqlite3.Error:
        return None
    if row is None:
        return None
    try:
        return json.loads(row[0])
    except (ValueError, TypeError):
        return row[0]


def store_set(path: str, scope: str, scope_id: str, field: str,
              value: Any) -> None:
    con = _store_connect(path)
    try:
        con.execute(
            "INSERT INTO sabalang_store(scope, scope_id, field, "
            "value, updated_at) VALUES(?,?,?,?,?) "
            "ON CONFLICT(scope, scope_id, field) DO UPDATE SET "
            "value=excluded.value, updated_at=excluded.updated_at",
            (scope, scope_id, field,
             json.dumps(value, ensure_ascii=False),
             datetime.now().isoformat(timespec="seconds")))
        con.commit()
    finally:
        con.close()


def store_guild_id(path: str) -> str:
    try:
        con = _store_connect(path, readonly=True)
        try:
            row = con.execute(
                "SELECT scope_id FROM sabalang_store "
                "WHERE scope='guild' LIMIT 1").fetchone()
        finally:
            con.close()
    except sqlite3.Error:
        return ""
    return row[0] if row else ""


def heartbeat_count(path: str) -> int | None:
    value = store_get(path, "global", "global", "heartbeat_count")
    return value if isinstance(value, int) else None


# 📌 バックアップ
def backup_file(path: str) -> str:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = f"{path}.bak-portal-{stamp}"
    if path.endswith(".db"):
        src = _store_connect(path, readonly=True)
        try:
            dst = sqlite3.connect(dest)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()
    else:
        shutil.copy2(path, dest)
    os.chmod(dest, 0o600)
    return dest


def restore_file(backup: str, path: str) -> None:
    if path.endswith(".db"):
        src = sqlite3.connect(f"file:{backup}?mode=ro", uri=True)
        try:
            dst = _store_connect(path)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()
    else:
        shutil.copy2(backup, path)


# 📌 値の検証
def validate_value(field: dict[str, Any], value: Any) -> Any:
    type_ = field["type"]
    label = field["label"]
    if type_ == "id":
        text = str(value or "").strip()
        if text and not _ID_RE.match(text):
            raise SettingsError(f"{label}: ID形式（15〜20桁の数字）"
                                "ではありません")
        return text
    if type_ == "id_list":
        text = str(value or "").strip()
        parts = [p.strip() for p in re.split(r"[,\s]+", text) if p.strip()]
        for part in parts:
            if not _ID_RE.match(part):
                raise SettingsError(f"{label}: ID形式でない値が"
                                    f"あります（{part[:24]}）")
        return ",".join(parts)
    if type_ == "flag":
        text = str(value or "").strip().lower()
        if text not in _FLAG_VALUES:
            raise SettingsError(f"{label}: on/off/空欄のいずれかに"
                                "してください")
        return text
    if type_ == "bool":
        if not isinstance(value, bool):
            raise SettingsError(f"{label}: true/false で指定して"
                                "ください")
        return value
    if type_ == "number":
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise SettingsError(f"{label}: 数値ではありません") from None
        if number < -1 or number > 100000:
            raise SettingsError(f"{label}: 範囲外です")
        return int(number) if number == int(number) else number
    if type_ == "text":
        text = str(value or "")
        if len(text) > 2000 or "\x00" in text:
            raise SettingsError(f"{label}: 長すぎるか不正な文字が"
                                "あります")
        return text
    if type_ == "dict_id":
        if not isinstance(value, dict) or len(value) > 300:
            raise SettingsError(f"{label}: 形式が不正です")
        result = {}
        for key, item in value.items():
            key = str(key).strip()
            item = str(item or "").strip()
            if not key or len(key) > 120:
                raise SettingsError(f"{label}: キーが不正です")
            if not _ID_RE.match(item):
                raise SettingsError(f"{label}: {key} の値がID形式"
                                    "ではありません")
            result[key] = item
        return result
    if type_ == "log_channels":
        if not isinstance(value, dict) or len(value) > 300:
            raise SettingsError(f"{label}: 形式が不正です")
        result = {}
        for key, item in value.items():
            key = str(key).strip()
            item = str(item or "").strip()
            # 💡 基本種別・対象つき（種別:対象ID）・旧形式
            # （種別_target）だけを許可する
            if not re.match(
                    r"^[a-z][a-z0-9_]*(:\d{15,20}|_target)?$", key):
                raise SettingsError(f"{label}: キーが不正です"
                                    f"（{key[:40]}）")
            if not _ID_RE.match(item):
                raise SettingsError(f"{label}: {key} の値がID形式"
                                    "ではありません")
            result[key] = item
        return result
    if type_ == "vc_lobbies":
        if not isinstance(value, dict) or len(value) > 100:
            raise SettingsError(f"{label}: 形式が不正です")
        result = {}
        for key, item in value.items():
            key = str(key).strip()
            if not _ID_RE.match(key):
                raise SettingsError(f"{label}: ロビーVC IDがID形式"
                                    f"ではありません（{key[:24]}）")
            if not isinstance(item, dict):
                raise SettingsError(f"{label}: {key} の設定形式が"
                                    "不正です")
            # 💡 未知キーは黙って落とさず拒否する（データ消失防止）
            unknown = set(item) - {"category_id", "mode", "base"}
            if unknown:
                raise SettingsError(
                    f"{label}: {key} に編集できない項目があります"
                    f"（{sorted(unknown)[0][:24]}）")
            category_id = str(item.get("category_id") or "").strip()
            if category_id and not _ID_RE.match(category_id):
                raise SettingsError(f"{label}: {key} の生成先"
                                    "カテゴリーIDがID形式では"
                                    "ありません")
            mode = str(item.get("mode") or "username").strip().lower()
            if mode not in ("username", "numbered"):
                raise SettingsError(f"{label}: {key} の命名方式は"
                                    "username / numbered の"
                                    "いずれかにしてください")
            base = str(item.get("base") or "").strip()
            if len(base) > 80 or any(
                    ord(char) < 0x20 or ord(char) == 0x7F
                    for char in base):
                raise SettingsError(f"{label}: {key} の基礎名は"
                                    "80文字以内で、改行等の制御文字"
                                    "を含めないでください")
            result[key] = {"category_id": category_id, "mode": mode,
                           "base": base}
        return result
    if type_ == "dict_text":
        if not isinstance(value, dict) or len(value) > 500:
            raise SettingsError(f"{label}: 形式が不正です")
        result = {}
        for key, item in value.items():
            key = str(key).strip()
            item = str(item or "").strip()
            if not key or len(key) > 100 or len(item) > 200:
                raise SettingsError(f"{label}: キーまたは値が"
                                    "長すぎます")
            result[key] = item
        return result
    if type_ == "dict_route":
        if not isinstance(value, dict) or len(value) > 50:
            raise SettingsError(f"{label}: 形式が不正です")
        result = {}
        for key, item in value.items():
            key = str(key).strip()
            if not key or len(key) > 80 or not isinstance(item, dict):
                raise SettingsError(f"{label}: ジャンル名が不正です")
            channel_id = str(item.get("channel_id", "")).strip()
            channel_name = str(item.get("channel_name", ""))[:120]
            if not _ID_RE.match(channel_id):
                raise SettingsError(f"{label}: {key} のチャンネルIDが"
                                    "不正です")
            result[key] = {"channel_id": channel_id,
                           "channel_name": channel_name}
        return result
    raise SettingsError(f"{label}: 編集できない項目です")


# 📌 対象の解決（ユニット→ストア/env パス）
def _exec_args(unit: str) -> list[str]:
    code, out = _run(["systemctl", "show", "--no-pager",
                      "--property=ExecStart,EnvironmentFiles,"
                      "WorkingDirectory", "--", unit])
    props = {}
    for line in out.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            props[key] = value
    argv_match = re.search(r"argv\[\]=([^;]+);", props.get("ExecStart", ""))
    argv = argv_match.group(1).split() if argv_match else []
    env_files = [t for t in (props.get("EnvironmentFiles") or "").split()
                 if t.startswith("/")]
    return argv, env_files, props.get("WorkingDirectory", "")


def _run(argv: list[str], timeout: float = 15.0) -> tuple[int, str]:
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""
    return proc.returncode, proc.stdout


def resolve_unit(unit: str) -> dict[str, Any]:
    argv, env_files, workdir = _exec_args(unit)
    store_path = ""
    if "--store" in argv:
        index = argv.index("--store")
        if index + 1 < len(argv):
            store_path = argv[index + 1]
    env_path = env_files[0] if env_files else ""
    env = read_env(env_path) if env_path else {}
    if not store_path:
        store_path = env.get("SABA_STORE_PATH", "")
    shared_path = env.get("SABA_SHARED_STORE_PATH", "")
    if not shared_path and store_path:
        candidate = str(Path(store_path).parent / "shared.db")
        if os.path.isfile(candidate):
            shared_path = candidate
    guild_id = ""
    for key in ("ALLOWED_GUILD_ID", "NIGHTCALM_ALLOWED_GUILD_IDS"):
        match = _ID_RE.search(env.get(key, ""))
        if match:
            guild_id = match.group(0)
            break
    if not guild_id and store_path and os.path.isfile(store_path):
        guild_id = store_guild_id(store_path)
    return {"store_path": store_path, "shared_path": shared_path,
            "env_path": env_path, "env": env, "guild_id": guild_id,
            "workdir": workdir}


# 📌 設定の取得
def get_settings(unit: str) -> dict[str, Any] | None:
    profile = profile_for(unit)
    if profile is None:
        return None
    if profile["kind"] == "sabanpu":
        return _sabanpu_settings()
    ctx = resolve_unit(unit)
    # 💡 読めない設定を空欄と誤認させないよう警告を付ける
    warnings = []
    for label, path in (("ストア", ctx["store_path"]),
                        ("共有ストア", ctx["shared_path"]),
                        ("env", ctx["env_path"])):
        if path and not os.access(path, os.R_OK):
            warnings.append(f"{label}（{path}）を読み取れません。"
                            "実行ユーザーの権限を確認してください。")
    fields = []
    for field in profile["fields"]:
        item = dict(field)
        source = field["source"]
        if source == "store" and ctx["store_path"]:
            value = store_get(ctx["store_path"], "guild",
                              ctx["guild_id"], field["key"])
        elif source == "shared" and ctx["shared_path"]:
            value = store_get(ctx["shared_path"], "guild",
                              ctx["guild_id"], field["key"])
        elif source == "shared_blacklist" and ctx["shared_path"]:
            value = _blacklist(ctx["shared_path"], ctx["guild_id"])
        elif source == "env":
            value = ctx["env"].get(field["key"], "")
        else:
            value = None
        if field["type"] == "readonly_count":
            if isinstance(value, (dict, list)):
                item["value"] = len(value)
            elif isinstance(value, int) and not isinstance(
                    value, bool):
                item["value"] = value
            else:
                item["value"] = 0
        elif field["type"] == "vc_lobbies":
            item["value"] = normalize_vc_lobbies(value)
        else:
            item["value"] = value
        if field["type"] == "log_channels":
            item["summary"] = log_channels_summary(value)
        fields.append(item)
    note = profile.get("note", "")
    if warnings:
        note = (note + " " if note else "") + " ".join(warnings)
    return {"kind": profile["kind"], "fields": fields,
            "note": note,
            "store_path": ctx["store_path"],
            "env_path": ctx["env_path"],
            "guild_id": ctx["guild_id"],
            "restart_required": True}


def _blacklist(shared_path: str, guild_id: str) -> list[str]:
    result = []
    try:
        con = _store_connect(shared_path, readonly=True)
        try:
            rows = con.execute(
                "SELECT scope_id, value FROM sabalang_store WHERE "
                "scope='member' AND field='blacklisted'").fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []
    for scope_id, value in rows:
        try:
            flagged = json.loads(value) is True
        except ValueError:
            flagged = False
        if flagged:
            result.append(scope_id.split(":")[-1])
    return result


def get_pm2_settings(name: str) -> dict[str, Any] | None:
    profile = pm2_profile_for(name)
    if profile is None:
        return None
    proc = next((p for p in pm2_processes() if p["name"] == name), None)
    env_path = str(Path(proc["cwd"]) / ".env") if proc else ""
    env = read_env(env_path) if env_path and os.path.isfile(env_path) \
        else {}
    fields = []
    for field in profile["fields"]:
        item = dict(field)
        item["value"] = env.get(field["key"], "")
        fields.append(item)
    return {"kind": profile["kind"], "fields": fields,
            "note": profile.get("note", ""), "env_path": env_path,
            "restart_required": True}


# 📌 鯖ばんぷ設定（guild_settings テーブル）
_SABANPU_DB = "/opt/sabanpu/data/sabanpu.db"
_SABANPU_FIELDS = [
    _f("notification_channel_id", "通知チャンネルID", "id", "sabanpu"),
    _f("mention_role_id", "メンションロールID", "id", "sabanpu"),
    _f("timezone", "タイムゾーン", "text", "sabanpu"),
    _f("quiet_start", "静音開始", "text", "sabanpu"),
    _f("quiet_end", "静音終了", "text", "sabanpu"),
    _f("thank_you_enabled", "お礼メッセージ有効", "bool", "sabanpu"),
    _f("reminder_repeat_minutes", "リマインド間隔（分）", "number",
       "sabanpu"),
    _f("reminder_max_count", "リマインド最大回数", "number", "sabanpu"),
    _f("topic_channel_id", "話題チャンネルID", "id", "sabanpu"),
    _f("topic_enabled", "話題投稿有効", "bool", "sabanpu"),
    _f("welcome_channel_id", "ようこそチャンネルID", "id", "sabanpu"),
    _f("welcome_message", "ようこそメッセージ", "text", "sabanpu"),
    _f("welcome_enabled", "ようこそ有効", "bool", "sabanpu"),
    _f("activity_enabled", "アクティビティ記録有効", "bool", "sabanpu"),
    _f("weekly_report_enabled", "週次レポート有効", "bool", "sabanpu"),
]


def _sabanpu_settings() -> dict[str, Any]:
    guilds = []
    bump_state = []
    try:
        con = sqlite3.connect(f"file:{_SABANPU_DB}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        try:
            for row in con.execute("SELECT * FROM guild_settings"):
                guilds.append(dict(row))
            for row in con.execute(
                    "SELECT guild_id, service_key, last_bumped_at, "
                    "next_at, reminder_count FROM bump_state"):
                bump_state.append(dict(row))
        finally:
            con.close()
    except sqlite3.Error:
        pass
    fields = []
    for guild in guilds:
        for field in _SABANPU_FIELDS:
            item = dict(field)
            item["key"] = f"{guild['guild_id']}:{field['key']}"
            item["label"] = (f"[{guild['guild_id']}] "
                             f"{field['label']}")
            value = guild.get(field["key"])
            if field["type"] == "bool":
                value = bool(value)
            item["value"] = value
            fields.append(item)
    note = "検知状態（bump_state）は表示のみです。"
    if not os.access(_SABANPU_DB, os.R_OK):
        note += (f" DB（{_SABANPU_DB}）を読み取れません。"
                 "実行ユーザーの権限を確認してください。")
    return {"kind": "sabanpu", "fields": fields,
            "bump_state": bump_state,
            "note": note,
            "restart_required": True}


def _restore_safely(backup: str, path: str) -> str:
    """ロールバック失敗で例外を出さず、理由を返す。"""
    try:
        restore_file(backup, path)
    except (OSError, sqlite3.Error) as exc:
        return f"{path}: {exc}"
    return ""


# 📌 保存→再起動→反映確認（失敗時はロールバック）
def _verify_unit(unit: str, store_path: str,
                 heartbeat_before: int | None) -> dict[str, Any]:
    deadline = time.time() + 30
    active = False
    while time.time() < deadline:
        if unit_detail(unit)["active_state"] == "active":
            active = True
            break
        time.sleep(1)
    errors = []
    sync_ok = False
    # 💡 起動直後は同期ログがまだ出ていないため、少し待って読む
    journal_deadline = time.time() + 25
    while True:
        code, out = _run(["journalctl", f"--unit={unit}", "-n", "80",
                          "--no-pager", "--output=short-iso",
                          "--since", "-2 min"], timeout=15)
        errors = []
        sync_ok = False
        for line in out.splitlines():
            if re.search(r"\b(ERROR|Traceback|CRITICAL)\b", line):
                errors.append(line[-200:])
            # 💡 コマンド同期・起動完了ログも反映確認の根拠にする
            # （heartbeat は間隔が長く、短時間では増えないことがある）
            if "コマンドを同期しました" in line \
                    or "が起動しました" in line:
                sync_ok = True
        if sync_ok or errors or time.time() >= journal_deadline:
            break
        time.sleep(2)
    heartbeat_after = None
    if store_path and heartbeat_before is not None and not sync_ok:
        wait_until = time.time() + 25
        while time.time() < wait_until:
            heartbeat_after = heartbeat_count(store_path)
            if heartbeat_after is not None and \
                    heartbeat_after > heartbeat_before:
                break
            time.sleep(2)
    heartbeat_ok = (heartbeat_before is None or
                    (heartbeat_after is not None and
                     heartbeat_after > heartbeat_before))
    return {"active": active, "errors": errors[-5:],
            "heartbeat_before": heartbeat_before,
            "heartbeat_after": heartbeat_after,
            "heartbeat_ok": heartbeat_ok,
            "sync_ok": sync_ok,
            "ok": active and not errors
            and (heartbeat_ok or sync_ok)}


def apply_unit_settings(
        unit: str, changes: dict[str, Any],
        restart: Callable[[], bool] | None = None,
        verify: Callable[[str, int | None], dict[str, Any]]
        | None = None) -> dict[str, Any]:
    """設定を保存し、対象だけ再起動して反映確認する。

    restart / verify を渡すと再起動先を差し替えられる。Docker 移行済み
    Bot ではコンテナ再起動とコンテナ側の確認を渡し、旧 systemd 版を
    起こして二重稼働にしない。
    """
    profile = profile_for(unit)
    if profile is None:
        raise SettingsError("このBotの設定編集には対応していません")
    if profile["kind"] == "sabanpu":
        return _apply_sabanpu(unit, changes, restart, verify)
    specs = {f["key"]: f for f in profile["fields"] if f["editable"]}
    unknown = set(changes) - set(specs)
    if unknown:
        raise SettingsError("編集できない項目が含まれています: "
                            + ", ".join(sorted(unknown)[:5]))
    if not changes:
        raise SettingsError("変更がありません")
    validated = {key: validate_value(specs[key], value)
                 for key, value in changes.items()}
    ctx = resolve_unit(unit)
    backups: dict[str, str] = {}
    store_changes = {k: v for k, v in validated.items()
                     if specs[k]["source"] == "store"}
    env_changes = {k: str(v) for k, v in validated.items()
                   if specs[k]["source"] == "env"}
    if store_changes:
        if not ctx["store_path"] or not ctx["guild_id"]:
            raise SettingsError("ストアまたはギルドIDを特定できません")
        backups[ctx["store_path"]] = backup_file(ctx["store_path"])
    if env_changes:
        if not ctx["env_path"]:
            raise SettingsError("env ファイルを特定できません")
        backups[ctx["env_path"]] = backup_file(ctx["env_path"])
    heartbeat_before = heartbeat_count(ctx["store_path"]) \
        if ctx["store_path"] else None
    for key, value in store_changes.items():
        store_set(ctx["store_path"], "guild", ctx["guild_id"],
                  key, value)
    if env_changes:
        write_env(ctx["env_path"], env_changes)
    restarted = restart() if restart is not None else _run(
        ["systemctl", "restart", "--", unit], timeout=60)[0] == 0
    verify_result = (verify(ctx["store_path"], heartbeat_before)
                     if verify is not None else _verify_unit(
                         unit, ctx["store_path"], heartbeat_before))
    rolled_back = False
    rollback_errors = []
    if not restarted or not verify_result["ok"]:
        for path, backup in backups.items():
            error = _restore_safely(backup, path)
            if error:
                rollback_errors.append(error)
        if restart is not None:
            restart()
        else:
            _run(["systemctl", "restart", "--", unit], timeout=60)
        verify_result = (verify(ctx["store_path"], None)
                         if verify is not None else _verify_unit(
                             unit, ctx["store_path"], None))
        rolled_back = True
    return {"ok": not rolled_back, "rolled_back": rolled_back,
            "rollback_errors": rollback_errors,
            "backups": list(backups.values()),
            "verify": verify_result,
            "changed": sorted(validated)}


def _apply_sabanpu(
        unit: str, changes: dict[str, Any],
        restart: Callable[[], bool] | None = None,
        verify: Callable[[str, int | None], dict[str, Any]]
        | None = None) -> dict[str, Any]:
    specs = {f["key"]: f for f in _SABANPU_FIELDS}
    parsed: dict[tuple[str, str], Any] = {}
    for key, value in changes.items():
        guild_id, _, field_key = key.partition(":")
        if field_key not in specs or not _ID_RE.match(guild_id):
            raise SettingsError(f"編集できない項目です: {key}")
        parsed[(guild_id, field_key)] = validate_value(
            specs[field_key], value)
    if not parsed:
        raise SettingsError("変更がありません")
    backup = backup_file(_SABANPU_DB)
    con = sqlite3.connect(_SABANPU_DB, timeout=10)
    try:
        for (guild_id, field_key), value in parsed.items():
            stored = int(value) if isinstance(value, bool) else value
            cursor = con.execute(
                f"UPDATE guild_settings SET {field_key}=? "
                "WHERE guild_id=?", (stored, guild_id))
            if cursor.rowcount == 0:
                raise SettingsError(f"ギルド {guild_id} の設定が"
                                    "ありません")
        con.commit()
    finally:
        con.close()
    restarted = restart() if restart is not None else _run(
        ["systemctl", "restart", "--", unit], timeout=60)[0] == 0
    verify_result = (verify("", None) if verify is not None
                     else _verify_unit(unit, "", None))
    rolled_back = False
    rollback_errors = []
    if not restarted or not verify_result["ok"]:
        error = _restore_safely(backup, _SABANPU_DB)
        if error:
            rollback_errors.append(error)
        if restart is not None:
            restart()
        else:
            _run(["systemctl", "restart", "--", unit], timeout=60)
        verify_result = (verify("", None) if verify is not None
                         else _verify_unit(unit, "", None))
        rolled_back = True
    return {"ok": not rolled_back, "rolled_back": rolled_back,
            "rollback_errors": rollback_errors,
            "backups": [backup], "verify": verify_result,
            "changed": sorted(changes)}


def apply_pm2_settings(name: str,
                       changes: dict[str, Any]) -> dict[str, Any]:
    from .bots import pm2_action
    profile = pm2_profile_for(name)
    if profile is None:
        raise SettingsError("このBotの設定編集には対応していません")
    specs = {f["key"]: f for f in profile["fields"] if f["editable"]}
    unknown = set(changes) - set(specs)
    if unknown:
        raise SettingsError("編集できない項目が含まれています: "
                            + ", ".join(sorted(unknown)[:5]))
    if not changes:
        raise SettingsError("変更がありません")
    validated = {key: str(validate_value(specs[key], value))
                 for key, value in changes.items()}
    proc = next((p for p in pm2_processes() if p["name"] == name), None)
    if proc is None:
        raise SettingsError("pm2 プロセスが見つかりません")
    env_path = str(Path(proc["cwd"]) / ".env")
    if not os.path.isfile(env_path):
        raise SettingsError("env ファイルがありません")
    backup = backup_file(env_path)
    write_env(env_path, validated)
    success, _message = pm2_action(name, "restart")
    verify = _verify_pm2(name)
    rolled_back = False
    if not success or not verify["ok"]:
        restore_file(backup, env_path)
        pm2_action(name, "restart")
        verify = _verify_pm2(name)
        rolled_back = True
    return {"ok": not rolled_back, "rolled_back": rolled_back,
            "backups": [backup], "verify": verify,
            "changed": sorted(validated)}


def _verify_pm2(name: str) -> dict[str, Any]:
    deadline = time.time() + 30
    online = False
    while time.time() < deadline:
        proc = next((p for p in pm2_processes()
                     if p["name"] == name), None)
        if proc and proc["status"] == "online":
            online = True
            break
        time.sleep(1)
    return {"active": online, "errors": [], "heartbeat_ok": True,
            "ok": online}
