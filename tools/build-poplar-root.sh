#!/bin/bash
# Build and verify G8341 (poplar) iOS 16.7.16 (20H392) rootfs (.img + .simg)
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Please run with sudo so mount_apfs / mount_hfs / rsync / tweaks run without timeout:" >&2
  echo "  sudo $0" >&2
  exit 1
fi

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
IPSW_DIR="$REPO_DIR/research/ipsw-x"
OUT_DIR="$REPO_DIR/out"
RAW_IMG="$OUT_DIR/ios16-root-poplar.img"
SIMG="$OUT_DIR/ios16-root-poplar.simg"

mkdir -p "$OUT_DIR"

"$REPO_DIR/tools/mkiosroot-mac.sh" --tweaks \
  "$IPSW_DIR/087-86698-044.dmg" \
  "$IPSW_DIR/087-86593-047.dmg" \
  "$IPSW_DIR/087-86715-047.dmg" \
  "$RAW_IMG" \
  16g

python3 "$REPO_DIR/tools/raw2simg.py" "$RAW_IMG" "$SIMG" --verify
if [[ -n "${SUDO_USER:-}" ]]; then
  chown "$SUDO_USER" "$RAW_IMG" "$SIMG"
fi
ls -lh "$RAW_IMG" "$SIMG"
