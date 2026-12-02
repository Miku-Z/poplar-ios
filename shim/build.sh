#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
CC=aarch64-linux-gnu-gcc
OBJCOPY=aarch64-linux-gnu-objcopy
DTB="${DTB:-../dtb/boot_appended.dtb}"
[ -f "$DTB" ] || { echo "error: DTB not found at $DTB" >&2; exit 1; }

CFLAGS="-O2 -ffreestanding -nostdlib -fno-pic -mgeneral-regs-only -mstrict-align -fno-stack-protector -Wall -Wextra"
[ "${STAGE1_PROBE:-0}" = 1 ] && CFLAGS="$CFLAGS -DSTAGE1_PROBE"
[ "${POSTMORTEM_DUMP:-0}" = 1 ] && CFLAGS="$CFLAGS -DPOSTMORTEM_DUMP"

mkdir -p out
SRCS="start.S shim.c console.c mmu.c fdt.c loader.c ufs.c wdt.c spmi.c gpu.c"
OBJS=""
C_OBJS=""
for f in $SRCS; do
	obj="out/${f%.*}.o"
	$CC $CFLAGS -c "$f" -o "$obj"
	OBJS="$OBJS $obj"
	[ "$f" != "start.S" ] && C_OBJS="$C_OBJS $obj"
done

# The image runs wherever ABL puts it with no relocation pass: only the
# header's image_size (start.o, linked at 0) may be an absolute address.
abs=$(aarch64-linux-gnu-readelf -r $C_OBJS | grep -c ABS64 || true)
[ "$abs" = 0 ] || { echo "error: $abs absolute relocations in C objects" >&2; exit 1; }

$CC $CFLAGS -static -T shim.ld -Wl,--build-id=none -Wl,-N $OBJS -o out/shim.elf
$OBJCOPY -O binary out/shim.elf out/Image

size=$(aarch64-linux-gnu-nm out/shim.elf | awk '$3=="_end"{print strtonum("0x"$1)}')
truncate -s "$size" out/Image

hdr=$(od -An -t u8 -j 16 -N 8 out/Image | tr -d " ")
[ "$hdr" = "$size" ] || { echo "error: Image header image_size ($hdr) != file size ($size)" >&2; exit 1; }

if [ -n "${1:-}" ]; then
	cp "$1" out/ramdisk.bin
else
	(cd out && rm -rf rd && mkdir rd && cd rd && find . | cpio -o -H newc --quiet | gzip -9 > ../ramdisk.bin)
fi

# Sony ABL requires gzip(Image) followed by raw appended DTB (Image.gz-dtb)
gzip -9 -n -c out/Image > out/Image.gz
cat out/Image.gz "$DTB" > out/Image.gz-dtb

OUT_IMG="${OUT_IMG:-out/shim-boot.img}"
[ "${STAGE1_PROBE:-0}" = 1 ] && OUT_IMG="out/poplar-stage1-probe.img"

mkbootimg --header_version 0 --kernel out/Image.gz-dtb --ramdisk out/ramdisk.bin \
	--base 0 --kernel_offset 0x8000 --ramdisk_offset 0x1000000 --second_offset 0 \
	--tags_offset 0x100 --pagesize 4096 \
	--os_version 9.0.0 --os_patch_level 2019-02 \
	--cmdline "androidboot.hardware=poplar" -o "$OUT_IMG"

ls -lh out/Image out/Image.gz-dtb "$OUT_IMG"
