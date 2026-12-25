# 📌 ServerGuard CLI
"""サブコマンド: init-config / check-config / list-checks / doctor /
test-notification / run / status / history。
終了コード: 0=正常、1=チェック失敗あり（doctor は error あり）、
2=設定・引数エラー、3=実行時エラー、4=別の実行と重なった。"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from . import __version__
from . import state as state_mod
from .config import EXAMPLE_CONFIG, ConfigError, load_config
from .doctor import run_doctor
from .notify import send_test_notifications
from .runner import run_once

DEFAULT_CONFIG = "serverguard.toml"


# 🧩 引数定義
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="serverguard",
        description="標準ライブラリのみで動く監視・対処ツール")
    parser.add_argument("--version", action="version",
                        version=f"ServerGuard {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init-config", help="設定例ファイルを書き出す")
    p_init.add_argument("--config", default=DEFAULT_CONFIG)
    p_init.add_argument("--force", action="store_true",
                        help="既存ファイルを上書きする（.bak へ退避）")

    p_check = sub.add_parser("check-config", help="設定を検証する")
    p_check.add_argument("--config", default=DEFAULT_CONFIG)

    p_list = sub.add_parser(
        "list-checks", help="設定済みチェック一覧を表示する")
    p_list.add_argument("--config", default=DEFAULT_CONFIG)
    p_list.add_argument("--json", action="store_true")

    p_doctor = sub.add_parser(
        "doctor", help="設定・権限・依存関係を診断する（読み取り専用）")
    p_doctor.add_argument("--config", default=DEFAULT_CONFIG)
    p_doctor.add_argument("--json", action="store_true")

    p_test = sub.add_parser(
        "test-notification",
        help="設定済み通知先へテスト通知を送る")
    p_test.add_argument("--config", default=DEFAULT_CONFIG)

    p_run = sub.add_parser("run", help="チェックを 1 回実行する")
    p_run.add_argument("--config", default=DEFAULT_CONFIG)
    p_run.add_argument("--dry-run", action="store_true",
                       help="対処・通知・状態保存を行わず結果だけ表示する")
    p_run.add_argument("--json", action="store_true", help="JSON で出力する")

    p_status = sub.add_parser("status", help="直近の状態を表示する")
    p_status.add_argument("--config", default=DEFAULT_CONFIG)
    p_status.add_argument("--json", action="store_true")

    p_history = sub.add_parser("history", help="イベント履歴を表示する")
    p_history.add_argument("--config", default=DEFAULT_CONFIG)
    p_history.add_argument("--limit", type=int, default=50)
    p_history.add_argument("--json", action="store_true")
    return parser


# 🤖 各サブコマンド
def _cmd_init_config(args: argparse.Namespace) -> int:
    path = Path(args.config)
    if path.exists() and not args.force:
        print(f"既に存在します（上書きしません）: {path}", file=sys.stderr)
        print("上書きする場合は --force を付けてください", file=sys.stderr)
        return 2
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        backup = path.with_name(path.name + ".bak")
        shutil.copy2(path, backup)
        print(f"既存設定を退避しました: {backup}")
    path.write_text(EXAMPLE_CONFIG, encoding="utf-8")
    os.chmod(path, 0o600)
    print(f"設定例を書き出しました: {path}（権限 600）")
    print("次に doctor で診断し、run --dry-run で判定を確認してください。")
    return 0


def _cmd_check_config(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    for warning in cfg.get("warnings", []):
        print(f"警告: {warning}")
    print(f"設定は正常です: チェック {len(cfg['checks'])} 件、"
          f"通知 {len(cfg['notifications'])} 件、"
          f"メンテナンス時間帯 {len(cfg.get('maintenance', []))} 件、"
          f"状態ディレクトリ {cfg['state_dir']}")
    return 0


def _cmd_list_checks(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    rows = []
    for check in cfg["checks"]:
        action = check.get("action") or {}
        rows.append({
            "name": check["name"],
            "type": check["type"],
            "failure_threshold": int(check.get(
                "failure_threshold", cfg["failure_threshold"])),
            "action": action.get("type"),
            "action_enabled": bool(action.get("enabled", False)),
        })
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    for row in rows:
        action_text = ""
        if row["action"]:
            state_text = "有効" if row["action_enabled"] else "無効"
            action_text = f"、対処 {row['action']}（{state_text}）"
        print(f"- {row['name']} [{row['type']}]"
              f" 連続失敗 {row['failure_threshold']} 回で障害確定"
              f"{action_text}")
    print(f"合計 {len(rows)} 件、通知 {len(cfg['notifications'])} 件")
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    results = run_doctor(cfg, args.config)
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        marks = {"ok": "OK  ", "warn": "注意", "error": "NG  "}
        for item in results:
            print(f"[{marks[item['level']]}] {item['name']}: "
                  f"{item['detail']}")
    return 1 if any(r["level"] == "error" for r in results) else 0


def _cmd_test_notification(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    if not cfg["notifications"]:
        print("通知先が未設定です。[[notifications]] を設定してから"
              "実行してください。", file=sys.stderr)
        return 2
    messages = send_test_notifications(cfg["notifications"])
    for message in messages:
        print(message)
    failed = any("失敗" in m or "スキップ" in m for m in messages)
    return 1 if failed else 0


def _cmd_run(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    report = run_once(cfg, dry_run=args.dry_run)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        mode = "（dry-run）" if args.dry_run else ""
        for result in report["results"]:
            mark = "OK  " if result["ok"] else "FAIL"
            maint = ""
            if result.get("maintenance"):
                reason = result.get("maintenance_reason") or "理由未記入"
                maint = f"、メンテナンス抑制中: {reason}"
            print(f"[{mark}] {result['name']}: {result['detail']}"
                  f"（状態 {result['status']}、"
                  f"連続失敗 {result['consecutive_failures']} 回{maint}）")
        for event in report["events"]:
            print(f"イベント: {event['event']} {event['check']}"
                  f" - {event['detail']}{mode}")
        for message in report["notifications"]:
            print(f"通知: {message}")
        print("結果: " + ("正常" if report["ok"] else "失敗あり") + mode)
    return 0 if report["ok"] else 1


def _cmd_status(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    state = state_mod.load_state(cfg["state_dir"])
    if args.json:
        print(json.dumps(state, ensure_ascii=False, indent=2))
        return 0
    checks = state.get("checks", {})
    if not checks:
        print("状態がまだありません。先に run を実行してください。")
        return 0
    print(f"最終更新: {state.get('updated_at')}")
    for name in sorted(checks):
        entry = checks[name]
        maint = ""
        if entry.get("maintenance"):
            reason = entry.get("maintenance_reason") or "理由未記入"
            maint = f" / メンテナンス抑制中: {reason}"
        print(f"- {name}: 状態 {entry.get('status')} / "
              f"{entry.get('detail', '')} / "
              f"連続失敗 {entry.get('consecutive_failures', 0)} 回{maint}")
    return 0


def _cmd_history(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    events = state_mod.load_events(cfg["state_dir"], limit=args.limit)
    if args.json:
        print(json.dumps(events, ensure_ascii=False, indent=2))
        return 0
    if not events:
        print("履歴はまだありません。")
        return 0
    for event in events:
        print(f"{event.get('time', '')} {event.get('event', '')} "
              f"{event.get('check', '')} - {event.get('detail', '')}")
    return 0


# 📌 メイン
def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers = {
        "init-config": _cmd_init_config,
        "check-config": _cmd_check_config,
        "list-checks": _cmd_list_checks,
        "doctor": _cmd_doctor,
        "test-notification": _cmd_test_notification,
        "run": _cmd_run,
        "status": _cmd_status,
        "history": _cmd_history,
    }
    try:
        return handlers[args.command](args)
    except state_mod.AlreadyRunningError as exc:
        print(str(exc), file=sys.stderr)
        return 4
    except ConfigError as exc:
        print(f"設定エラー: {exc}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        return 3
    except Exception as exc:
        print(f"実行時エラー: {exc.__class__.__name__}: {exc}",
              file=sys.stderr)
        return 3
