#!/bin/sh
# ------------------------------------------------------------
# ServerPortal / ServerGuard インストール
# 既存設定は上書きしません。--dry-run で実行内容だけ表示します。
# 使い方: ./install.sh [--dry-run] [--prefix DIR] [--config-dir DIR]
# ------------------------------------------------------------
set -eu

PREFIX="/opt/serverportal-serverguard"
CONFIG_DIR="/etc/serverportal-serverguard"
DRY_RUN=0

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY_RUN=1; shift ;;
    --prefix) PREFIX="$2"; shift 2 ;;
    --config-dir) CONFIG_DIR="$2"; shift 2 ;;
    *) echo "不明な引数です: $1" >&2; exit 2 ;;
  esac
done

SRC_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

run() {
  if [ "$DRY_RUN" = "1" ]; then
    echo "[dry-run] $*"
  else
    echo "+ $*"
    "$@"
  fi
}

# ----------------------------------
# Python バージョン確認（3.11 以上）
# ----------------------------------
if [ "$DRY_RUN" = "0" ]; then
  python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' || {
    echo "Python 3.11 以上が必要です" >&2
    exit 1
  }
fi

# ------------------
# プログラム配置
# ------------------
run mkdir -p "$PREFIX"
# ------------------------------------------------
# __pycache__ を除いて配置（古い .pyc の混入防止）
# ------------------------------------------------
if [ "$DRY_RUN" = "1" ]; then
  echo "[dry-run] serverportal / serverguard を $PREFIX へ配置"
else
  for pkg in serverportal serverguard; do
    mkdir -p "$PREFIX/$pkg"
    cp "$SRC_DIR/$pkg"/*.py "$PREFIX/$pkg/"
  done
fi
run cp -R "$SRC_DIR/config" "$SRC_DIR/deploy" "$SRC_DIR/docs" "$PREFIX/"
run cp "$SRC_DIR/README.md" "$SRC_DIR/SECURITY.md" "$SRC_DIR/LICENSE" \
  "$SRC_DIR/CHANGELOG.md" "$PREFIX/"

# ------------------------------
# 設定配置（既存は上書きしない）
# ------------------------------
run mkdir -p "$CONFIG_DIR"
for name in serverportal serverguard; do
  if [ -e "$CONFIG_DIR/$name.toml" ]; then
    echo "既存設定を保持します: $CONFIG_DIR/$name.toml"
  else
    run cp "$SRC_DIR/config/$name.example.toml" "$CONFIG_DIR/$name.toml"
    run chmod 600 "$CONFIG_DIR/$name.toml"
  fi
done

# ------------------
# 状態ディレクトリ
# ------------------
run mkdir -p /var/lib/serverportal /var/lib/serverguard

echo ""
echo "インストール完了（dry-run=$DRY_RUN）"
echo "次の手順:"
echo "  1. $CONFIG_DIR/serverportal.toml と serverguard.toml を編集"
echo "  2. cd $PREFIX && python3 -m serverportal set-password --config $CONFIG_DIR/serverportal.toml"
echo "  3. cd $PREFIX && python3 -m serverguard doctor --config $CONFIG_DIR/serverguard.toml"
echo "  4. cd $PREFIX && python3 -m serverportal doctor --config $CONFIG_DIR/serverportal.toml"
echo "  5. systemd を使う場合は deploy/*.service と *.timer を配置して有効化（README 参照）"
