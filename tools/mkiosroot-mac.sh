#!/bin/bash
# macOS port of ios-sweet mkiosroot.sh — build raw Case-sensitive Journaled HFS+ iOS root
# usage: mkiosroot-mac.sh [--tweaks] OS.dmg SYSOS.dmg APPOS.dmg OUT.img [SIZE]
set -euo pipefail

RUN_TWEAKS=0
if [[ "${1:-}" == "--tweaks" ]]; then
  RUN_TWEAKS=1
  shift
fi
[[ $# -ge 4 ]] || { echo "usage: $0 [--tweaks] OS.dmg SYSOS.dmg APPOS.dmg OUT.img [SIZE]" >&2; exit 2; }

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
os=$(realpath "$1"); sysos=$(realpath "$2"); appos=$(realpath "$3")
out_dir=$(mkdir -p "$(dirname "$4")" && cd "$(dirname "$4")" && pwd)
out="$out_dir/$(basename "$4")"
size=${5:-16g}
[[ ! -e $out ]] || { echo "refusing to overwrite $out" >&2; exit 1; }

work=$(mktemp -d); mounts=(); devs=()
cleanup(){
  for m in "${mounts[@]:-}"; do sudo umount "$m" 2>/dev/null || true; done
  for d in "${devs[@]:-}"; do hdiutil detach "$d" -force 2>/dev/null || true; done
  rm -rf "$work"
}
trap cleanup EXIT

attach_plist(){
  # Print "<top_dev> <vol_dev>" using structured plist output (locale-safe)
  python3 - "$@" <<'PY'
import plistlib, subprocess, sys
raw = subprocess.check_output(['hdiutil', 'attach', '-plist', '-nomount', *sys.argv[1:]])
ents = plistlib.loads(raw).get('system-entities', [])
top = ents[0]['dev-entry']
vol = next((e['dev-entry'] for e in ents if e.get('potentially-mountable')), top)
print(top, vol)
PY
}

apfs_mount(){ # raw/UDIF APFS dmg -> mount at $2
  mkdir "$work/$2"
  local flags=(-readonly)
  [[ "${3:-raw}" == "raw" ]] && flags+=(-imagekey diskimages-class=CRawDiskImage)
  read -r top vol < <(attach_plist "${flags[@]}" "$1")
  devs+=("$top")
  sudo mount_apfs -o ro,nobrowse "$vol" "$work/$2" 2>/dev/null || sudo mount -t apfs -o ro,nobrowse "$vol" "$work/$2"
  mounts+=("$work/$2")
  echo "mounted $1 -> $work/$2 ($vol, base=$top)"
}

apfs_mount "$os" os udif
apfs_mount "$sysos" sysos raw
apfs_mount "$appos" appos raw

# Create partitionless (-layout NONE) Case-sensitive Journaled HFS+ sparseimage
sparse_img="$work/iOSRoot.sparseimage"
[[ "$out" == *.sparseimage ]] && sparse_img="$out"
hdiutil create -size "$size" -layout NONE -fs "Case-sensitive Journaled HFS+" -volname iOSRoot -type SPARSE -o "${sparse_img%.sparseimage}"
read -r hdev hvol < <(attach_plist "$sparse_img")
devs+=("$hdev")
mkdir "$work/root"
sudo mount -t hfs -o nobrowse "$hvol" "$work/root"
mounts=("$work/root" "${mounts[@]}")

copy(){ echo "copy $1 -> ${2#$work/root}"; sudo mkdir -p "$2"; sudo rsync -aH --numeric-ids "$1/" "$2/"; }
copy "$work/os" "$work/root"
copy "$work/sysos" "$work/root/private/preboot/Cryptexes/OS"
copy "$work/appos" "$work/root/private/preboot/Cryptexes/App"

dsc=private/preboot/Cryptexes/OS/System/Library/Caches/com.apple.dyld
sudo mkdir -p "$work/root/System/Library/Caches/com.apple.dyld"
for f in "$work/root/$dsc"/*; do
  sudo ln "$f" "$work/root/System/Library/Caches/com.apple.dyld/${f##*/}" 2>/dev/null || true
done

for c in OS App; do
  (cd "$work/root/private/preboot/Cryptexes/$c" && sudo find . ! -type d ! -path './System/Library/Caches/com.apple.dyld/*') |
  while IFS= read -r f; do
    f=${f#./}
    if ! sudo test -e "$work/root/$f" && ! sudo test -L "$work/root/$f"; then
      sudo mkdir -p "$work/root/$(dirname "$f")"
      src="$work/root/private/preboot/Cryptexes/$c/$f"
      if sudo test -L "$src"; then sudo cp -P "$src" "$work/root/$f"; else sudo ln "$src" "$work/root/$f"; fi
      echo "linked $c:/$f"
    fi
  done
done

db="$work/root/private/var/db"
sudo install -d -o 272 -g 272 -m 0751 "$db/diagnostics"
sudo install -d -o 272 -g 272 -m 0755 "$db/uuidtext" "$db/diagnostics/timesync"
for d in diagnostics uuidtext diagnostics/timesync; do
  sudo install -o 272 -g 272 -m 0644 /dev/null "$db/$d/.migrated"
done
sudo install -d -m 0700 -o 0 -g 0 "$work/root/private/var/keybags"
printf '%s\n' '<?xml version="1.0" encoding="UTF-8"?>' \
 '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">' \
 '<plist version="1.0"><dict><key>KeyBagKeys</key><data>U1dFRVQ=</data></dict></plist>' > "$work/systembag.kb"
sudo install -m 0600 -o 0 -g 0 "$work/systembag.kb" "$work/root/private/var/keybags/systembag.kb"

if [[ "$RUN_TWEAKS" == 1 ]]; then
  echo "applying sweet-root-tweaks.py (gl5 recipe)..."
  sudo python3 "$SCRIPT_DIR/sweet-root-tweaks.py" "$work/root"
fi

df -h "$work/root"
sudo umount "$work/root"; mounts=("${mounts[@]:1}")
sudo fsck_hfs -fy "$hvol" || true
sudo fsck_hfs -fn "$hvol"
hdiutil detach "$hdev" -force; devs=("${devs[@]:1}")

if [[ "$out" != *.sparseimage ]]; then
  echo "converting sparseimage -> raw HFSX ($out)..."
  hdiutil convert "$sparse_img" -format UDTO -o "$work/raw_out"
  mv "$work/raw_out.cdr" "$out"
fi
if [[ -n "${SUDO_USER:-}" ]]; then
  chown "$SUDO_USER" "$out"
fi
echo "DONE: $out ($(stat -f %z "$out") bytes)"
