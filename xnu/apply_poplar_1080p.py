#!/usr/bin/env python3
"""Apply surgical Sony Xperia XZ1 (G8341 / poplar, 1080x1920) display & touch
adaptations on top of the pinned ios-xperia-xz1c (lilac, 720x1280) XNU tree.

Every replacement asserts exact expected source lines so upstream drift fails
loudly instead of silently mis-patching.
"""
import argparse
import subprocess
import sys
from pathlib import Path


PATCHES = [
    (
        "osfmk/arm64/sweet_early.c",
        [
            (
                "#define EARLY_WIDTH 720u\n#define EARLY_HEIGHT 1280u\n#define EARLY_STRIDE (2160u / 3)",
                "#define EARLY_WIDTH 1080u\n#define EARLY_HEIGHT 1920u\n#define EARLY_STRIDE (3240u / 3)",
            ),
        ],
    ),
    (
        "bsd/dev/sweet_touch_rmi4.c",
        [
            (
                "#define TP_DOMAIN_X            2159u\n"
                "#define TP_DOMAIN_Y            3839u\n"
                "#define PANEL_X                720u\n"
                "#define PANEL_Y                1280u",
                "#define TP_DOMAIN_X            1079u\n"
                "#define TP_DOMAIN_Y            1919u\n"
                "#define PANEL_X                1080u\n"
                "#define PANEL_Y                1920u",
            ),
        ],
    ),
    (
        "iokit/Kernel/arm/hid/SweetTouchGeometry.h",
        [
            (
                "#define LILAC_TOUCH_W 720\n#define LILAC_TOUCH_H 1280",
                "#define LILAC_TOUCH_W 1080\n#define LILAC_TOUCH_H 1920",
            ),
        ],
    ),
    (
        "iokit/Kernel/arm/hid/SweetHID.cpp",
        [
            (
                "\tfLogicalW = native ? 720 : 1125;\n"
                "\tfLogicalH = native ? 1280 : 2436;\n"
                "\tfOffX = (fLogicalW - 720) / 2;\n"
                "\tfOffY = (fLogicalH - 1280) / 2;",
                "\tfLogicalW = native ? 1080 : 1125;\n"
                "\tfLogicalH = native ? 1920 : 2436;\n"
                "\tfOffX = (fLogicalW - 1080) / 2;\n"
                "\tfOffY = (fLogicalH - 1920) / 2;",
            ),
            (
                "\tif (fFullTouch || fXform == 8) {\n"
                "\t\tnx = (IOFixed)((int64_t)x << 16) / 720;\n"
                "\t\tny = (IOFixed)((int64_t)y << 16) / 1280;",
                "\tif (fFullTouch || fXform == 8) {\n"
                "\t\tnx = (IOFixed)((int64_t)x << 16) / 1080;\n"
                "\t\tny = (IOFixed)((int64_t)y << 16) / 1920;",
            ),
            (
                "\t\tint64_t u = ((int64_t)y * fLogicalW) / 1280;\n"
                "\t\tint64_t v = ((int64_t)x * fLogicalH) / 720;",
                "\t\tint64_t u = ((int64_t)y * fLogicalW) / 1920;\n"
                "\t\tint64_t v = ((int64_t)x * fLogicalH) / 1080;",
            ),
        ],
    ),
    (
        "bsd/dev/sweet_gpu.c",
        [
            (
                "\t\tfor (uint32_t i = 0; i < 720u * 1280u; i++)",
                "\t\tfor (uint32_t i = 0; i < 1080u * 1920u; i++)",
            ),
            (
                "\tsweet_beacon_cell(0, 0, 720, 1280, 0x00ff00ffu);",
                "\tsweet_beacon_cell(0, 0, 1080, 1920, 0x00ff00ffu);",
            ),
        ],
    ),
    (
        "iokit/Kernel/arm/SweetFramebuffer.cpp",
        [
            (
                "\t\t\t\tfor (uint32_t y = 0; y < 1280; y++) {\n"
                "\t\t\t\t\tfor (uint32_t x = 0; x < 720; x++) {\n"
                "\t\t\t\t\t\tpool[y * 720u + x] = bars[x / 90u];\n"
                "\t\t\t\t\t}\n"
                "\t\t\t\t}\n"
                "\t\t\t\t__asm__ volatile(\"dsb sy\" ::: \"memory\");\n"
                "\t\t\t\tfVig0[0x00 / 4] = (1280u << 16) | 720u;\n"
                "\t\t\t\tfVig0[0x08 / 4] = 0;\n"
                "\t\t\t\tfVig0[0x0c / 4] = (1280u << 16) | 720u;\n"
                "\t\t\t\tfVig0[0x10 / 4] = 0;\n"
                "\t\t\t\tfVig0[0x14 / 4] = 0x96000000u;\n"
                "\t\t\t\tfVig0[0x24 / 4] = 720u * 4u;",
                "\t\t\t\tfor (uint32_t y = 0; y < 1920; y++) {\n"
                "\t\t\t\t\tfor (uint32_t x = 0; x < 1080; x++) {\n"
                "\t\t\t\t\t\tpool[y * 1080u + x] = bars[x / 135u];\n"
                "\t\t\t\t\t}\n"
                "\t\t\t\t}\n"
                "\t\t\t\t__asm__ volatile(\"dsb sy\" ::: \"memory\");\n"
                "\t\t\t\tfVig0[0x00 / 4] = (1920u << 16) | 1080u;\n"
                "\t\t\t\tfVig0[0x08 / 4] = 0;\n"
                "\t\t\t\tfVig0[0x0c / 4] = (1920u << 16) | 1080u;\n"
                "\t\t\t\tfVig0[0x10 / 4] = 0;\n"
                "\t\t\t\tfVig0[0x14 / 4] = 0x96000000u;\n"
                "\t\t\t\tfVig0[0x24 / 4] = 1080u * 4u;",
            ),
        ],
    ),
    (
        "iokit/Kernel/IOUserServer.cpp",
        [
            # lilac-current.patch includes 0090 (Xcode 26 iig-440 IORPC.kernelContent).
            # When compiled with Xcode 15 (iig-286) on CI, generated stubs leave
            # rpc.kernelContent == NULL, causing IOUserServer.cpp:6091 assert!
            # Fall back cleanly to IORPCMessageFromMach when kernelContent is NULL.
            (
                "\tassert(rpc.sendSize >= (sizeof(IORPCMessageMach) + sizeof(IORPCMessage)));\n"
                "\tmessage = rpc.kernelContent;\n"
                "\tif (!message) {",
                "\tassert(rpc.sendSize >= (sizeof(IORPCMessageMach) + sizeof(IORPCMessage)));\n"
                "\tmessage = rpc.kernelContent ? rpc.kernelContent : IORPCMessageFromMach(rpc.message, false);\n"
                "\tif (!message) {",
            ),
            (
                "\tIOReturn       ret;\n"
                "\tIORPCMessage * message;\n"
                "\n"
                "\tmessage = rpc.kernelContent;\n"
                "\tif (!message) {",
                "\tIOReturn       ret;\n"
                "\tIORPCMessage * message;\n"
                "\n"
                "\tmessage = rpc.kernelContent ? rpc.kernelContent : IORPCMessageFromMach(rpc.message, false);\n"
                "\tif (!message) {",
            ),
            (
                "\tassert(sendSize >= (sizeof(IORPCMessageMach) + sizeof(IORPCMessage)));\n"
                "\n"
                "\tmessage = rpc.kernelContent;\n"
                "\tif (!message) {",
                "\tassert(sendSize >= (sizeof(IORPCMessageMach) + sizeof(IORPCMessage)));\n"
                "\n"
                "\tmessage = rpc.kernelContent ? rpc.kernelContent : IORPCMessageFromMach(mach, false);\n"
                "\tif (!message) {",
            ),
        ],
    ),
]


def patch_file(xnu_root: Path, rel_path: str, replacements: list[tuple[str, str]]) -> None:
    target = xnu_root / rel_path
    if not target.exists():
        raise FileNotFoundError(f"Expected XNU source file missing: {target}")
    raw = target.read_bytes()
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8").replace("\r\n", "\n")

    for old, new in replacements:
        count = text.count(old)
        if count != 1:
            raise RuntimeError(
                f"{rel_path}: expected 1 match for snippet, found {count}:\n{old}"
            )
        text = text.replace(old, new, 1)

    out = text.replace("\n", "\r\n") if crlf else text
    target.write_bytes(out.encode("utf-8"))
    print(f"[OK] Patched {rel_path} ({len(replacements)} hunk(s))")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("xnu_dir", help="Path to patched XNU source tree (e.g. build/dxb/xnu)")
    args = ap.parse_args()
    xnu_root = Path(args.xnu_dir).resolve()

    for rel_path, reps in PATCHES:
        patch_file(xnu_root, rel_path, reps)

    print("\n=== Poplar 1080p overlay diff summary ===")
    subprocess.run(
        ["git", "-C", str(xnu_root), "diff", "--stat"],
        check=False,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
