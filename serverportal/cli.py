# ------------------
# ServerPortal CLI
# ------------------
"""サブコマンド: init-config / check-config / set-password /
hash-password / doctor / serve。
終了コード: 0=正常、2=設定・引数エラー、3=実行時エラー。"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import sys
from pathlib import Path

from . import __version__
from .auth import hash_password
from .config import EXAMPLE_CONFIG, ConfigError, is_loopback, load_config
from .doctor import run_doctor
from .password_config import set_password_in_config
from .server import serve

DEFAULT_CONFIG = "serverportal.toml"


# ------------------
# 引数定義
# ------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="serverportal",
        description="標準ライブラリのみで動くサーバー状態表示ポータル")
    parser.add_argument("--version", action="version",
                        version=f"ServerPortal {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init-config", help="設定例ファイルを書き出す")
    p_init.add_argument("--config", default=DEFAULT_CONFIG)
    p_init.add_argument("--force", action="store_true",
                        help="既存ファイルを上書きする（.bak へ退避）")
    p_init.add_argument("--set-password", action="store_true",
                        help="作成後に対話入力でパスワードも設定する")
    p_init.add_argument("--password-env", metavar="VAR",
                        help="パスワードを読む環境変数名（作成時に設定）")

    p_check = sub.add_parser("check-config", help="設定を検証する")
    p_check.add_argument("--config", default=DEFAULT_CONFIG)

    p_hash = sub.add_parser(
        "hash-password",
        help="パスワードハッシュを生成する（設定ファイルへ貼る）")
    p_hash.add_argument("--from-env", metavar="VAR",
                        help="パスワードを読む環境変数名"
                             "（省略時は対話入力、非対話時は標準入力）")

    p_set = sub.add_parser(
        "set-password",
        help="対話入力したパスワードを設定ファイルへ書き込む")
    p_set.add_argument("--config", default=DEFAULT_CONFIG)
    p_set.add_argument("--from-env", metavar="VAR",
                       help="パスワードを読む環境変数名"
                            "（省略時は対話入力）")

    p_doctor = sub.add_parser(
        "doctor", help="設定・権限・依存関係を診断する（読み取り専用）")
    p_doctor.add_argument("--config", default=DEFAULT_CONFIG)
    p_doctor.add_argument("--json", action="store_true")

    p_serve = sub.add_parser("serve", help="ポータルを起動する")
    p_serve.add_argument("--config", default=DEFAULT_CONFIG)
    return parser


# ------------------
# 各サブコマンド
# ------------------
def _read_password(env_name: str | None) -> str | None:
    """環境変数または対話入力からパスワードを読む。失敗時 None。"""
    if env_name:
        value = os.environ.get(env_name, "")
        if not value:
            print(f"環境変数 {env_name} が未設定または空です",
                  file=sys.stderr)
            return None
        return value
    if not sys.stdin.isatty():
        print("対話入力できない環境です。--from-env で環境変数名を"
              "指定してください", file=sys.stderr)
        return None
    value = getpass.getpass("新しいパスワード（8 文字以上）: ")
    confirm = getpass.getpass("確認のためもう一度: ")
    if value != confirm:
        print("パスワードが一致しません", file=sys.stderr)
        return None
    return value


def _cmd_init_config(args: argparse.Namespace) -> int:
    path = Path(args.config)
    password = None
    if args.set_password or args.password_env:
        password = _read_password(args.password_env)
        if password is None:
            return 2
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
    if password is not None:
        set_password_in_config(path, password)
        print("パスワードを設定しました。")
    else:
        print("次に set-password でパスワードを設定してください: "
              f"python3 -m serverportal set-password --config {path}")
    return 0


def _cmd_set_password(args: argparse.Namespace) -> int:
    password = _read_password(args.from_env)
    if password is None:
        return 2
    backup = set_password_in_config(args.config, password)
    print(f"パスワードを設定しました: {args.config}")
    print(f"変更前バックアップ: {backup}")
    print("反映するには Portal を再起動してください"
          "（systemd の場合は systemctl restart serverportal）。")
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


def _cmd_check_config(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    mode = "パスワード認証あり" if cfg["password_hash"] \
        else "パスワード未設定（ループバック専用）"
    for warning in cfg.get("warnings", []):
        print(f"警告: {warning}")
    print(f"設定は正常です: {cfg['bind']}:{cfg['port']}、{mode}、"
          f"サービス {len(cfg['services'])} 件、"
          f"ピア {len(cfg['peers'])} 件、"
          f"操作 {'有効' if cfg['allow_actions'] else '無効'}")
    if not is_loopback(str(cfg["bind"])):
        print("注意: ループバック以外へバインドします。"
              "リバースプロキシで TLS を終端することを強く推奨します。")
    return 0


def _cmd_hash_password(args: argparse.Namespace) -> int:
    if args.from_env:
        password = os.environ.get(args.from_env, "")
        if not password:
            print(f"環境変数 {args.from_env} が未設定または空です",
                  file=sys.stderr)
            return 2
    elif sys.stdin.isatty():
        password = getpass.getpass("パスワード: ")
        confirm = getpass.getpass("確認のためもう一度: ")
        if password != confirm:
            print("パスワードが一致しません", file=sys.stderr)
            return 2
    else:
        password = sys.stdin.read().rstrip("\n")
    if len(password) < 8:
        print("パスワードは 8 文字以上にしてください", file=sys.stderr)
        return 2
    print(hash_password(password))
    print("上の 1 行を設定ファイルの password_hash = \"...\" に"
          "貼ってください。", file=sys.stderr)
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    return serve(cfg)


# ------------------
# メイン
# ------------------
def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers = {
        "init-config": _cmd_init_config,
        "check-config": _cmd_check_config,
        "hash-password": _cmd_hash_password,
        "set-password": _cmd_set_password,
        "doctor": _cmd_doctor,
        "serve": _cmd_serve,
    }
    try:
        return handlers[args.command](args)
    except ConfigError as exc:
        print(f"設定エラー: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"実行時エラー: {exc.__class__.__name__}: {exc}",
              file=sys.stderr)
        return 3
