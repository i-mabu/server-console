#!/bin/sh
# ------------------------------------------------------------
# ServerPortal / ServerGuard アンインストール
# プログラムだけ削除し、設定と状態データは残します。
# 設定・状態も消す場合は --purge を付けてください（要確認）。
# 使い方: ./uninstall.sh [--dry-run] [--purge] [--prefix DIR] [--config-dir DIR]
# ------------------------------------------------------------
set -eu

PREFIX="/opt/serverportal-serverguard"
CONFIG_DIR="/etc/serverportal-serverguard"
DRY_RUN=0
PURGE=0

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY_RUN=1; shift ;;
    --purge) PURGE=1; shift ;;
    --prefix) PREFIX="$2"; shift 2 ;;
    --config-dir) CONFIG_DIR="$2"; shift 2 ;;
    *) echo "不明な引数です: $1" >&2; exit 2 ;;
  esac
done

run() {
  if [ "$DRY_RUN" = "1" ]; then
    echo "[dry-run] $*"
  else
    echo "+ $*"
    "$@"
  fi
}

# ------------------------------
# 誤削除防止のため配置先名を確認
# ------------------------------
case "$PREFIX" in
  */serverportal-serverguard) ;;
  *)
    echo "安全のため、末尾が serverportal-serverguard の配置先だけ削除します: $PREFIX" >&2
    exit 2
    ;;
esac

run rm -rf "$PREFIX"

if [ "$PURGE" = "1" ]; then
  echo "設定と状態データも削除します: $CONFIG_DIR /var/lib/serverportal /var/lib/serverguard"
  run rm -rf "$CONFIG_DIR" /var/lib/serverportal /var/lib/serverguard
else
  echo "設定（$CONFIG_DIR）と状態データ（/var/lib/serverportal, /var/lib/serverguard）は残しました"
fi

echo "systemd unit を配置していた場合は手動で無効化・削除してください:"
echo "  systemctl disable --now serverportal.service serverguard.timer"
echo "  rm /etc/systemd/system/serverportal.service /etc/systemd/system/serverguard.service /etc/systemd/system/serverguard.timer"
echo "  systemctl daemon-reload"
