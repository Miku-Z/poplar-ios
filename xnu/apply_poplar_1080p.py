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
                "\t/* Disabled on G8341 1080p BGR888: 4 MiB beacon map faults past row 1456 */",
            ),
            (
                "sweet_beacon_cell(int x, int y, int w, int h, uint32_t color)\n{",
                "sweet_beacon_cell(int x, int y, int w, int h, uint32_t color)\n{\n\t(void)x; (void)y; (void)w; (void)h; (void)color;\n\treturn;",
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
            # Fuse full-screen 1:1 bootscan blit directly from GPU BGRA surface -> WC VRAM
            # (eliminating 8.3 MB fRgbScratch double-copy + 6.2 MB dcache clean on WC memory).
            (
                "\tbool wrote = false;\n",
                "\tbool wrote = false;\n"
                "\tbool directPacked = false;\n",
            ),
            (
                "\t\tif (s->pixelFormat == SWEET_FB_FORMAT_BGRA || rgba || s->pixelFormat == 0) {\n"
                "\t\t\twrote |= sweet_fb_blit((const uint8_t *)(src + s->offset), s->width, s->height,\n"
                "\t\t\t    s->bytesPerRow, rgba, fBootScan ? fRgbScratch : (uint8_t *)fPixels, fWidth, fHeight, fBootScan ? fSurfRowBytes : fRowBytes,\n"
                "\t\t\t    sr, dr, fXform, fFilter, fXmap, fYmap) != 0;\n"
                "\t\t}\n"
                "\t\tstatic unsigned logged;\n"
                "\t\tif (logged++ < 4)\n"
                "\t\t\tIOLog(\"SWEET FB: blit %u %ux%u -> %ux%u stride=%u filter=%d rgba=%d\\n\",\n"
                "\t\t\t    id, s->width, s->height, fWidth, fHeight, fRowBytes, fFilter, rgba);\n"
                "\t\ts->release();\n"
                "\t}\n"
                "\tif (wrote) {\n"
                "\t\tif (fBootScan) sweet_pack_bgr24(fRgbScratch,fSurfRowBytes,(uint8_t *)fPixels,fRowBytes,fWidth,fHeight);\n"
                "\t\tstatic unsigned commits;\n"
                "\t\tif (commits++<4) scanState(\"cpu-commit\");\n"
                "\t\tflush_dcache64((addr64_t)fPixels, (unsigned)((uint64_t)fHeight * fRowBytes), FALSE);\n"
                "\t\tscanFrom(fBootSrc, fBootStride);\n"
                "\t}",
                "\t\tif (s->pixelFormat == SWEET_FB_FORMAT_BGRA || rgba || s->pixelFormat == 0) {\n"
                "\t\t\tif (fBootScan && !rgba && fXform == 0 &&\n"
                "\t\t\t    sr.x == 0 && sr.y == 0 && (uint32_t)sr.w == fWidth && (uint32_t)sr.h == fHeight &&\n"
                "\t\t\t    dr.x == 0 && dr.y == 0 && (uint32_t)dr.w == fWidth && (uint32_t)dr.h == fHeight) {\n"
                "\t\t\t\twrote |= sweet_pack_bgr24((const uint8_t *)(src + s->offset), s->bytesPerRow,\n"
                "\t\t\t\t    (uint8_t *)fPixels, fRowBytes, fWidth, fHeight) != 0;\n"
                "\t\t\t\tdirectPacked = true;\n"
                "\t\t\t} else {\n"
                "\t\t\t\twrote |= sweet_fb_blit((const uint8_t *)(src + s->offset), s->width, s->height,\n"
                "\t\t\t\t    s->bytesPerRow, rgba, fBootScan ? fRgbScratch : (uint8_t *)fPixels, fWidth, fHeight, fBootScan ? fSurfRowBytes : fRowBytes,\n"
                "\t\t\t\t    sr, dr, fXform, fFilter, fXmap, fYmap) != 0;\n"
                "\t\t\t}\n"
                "\t\t}\n"
                "\t\tstatic unsigned logged;\n"
                "\t\tif (logged++ < 4)\n"
                "\t\t\tIOLog(\"SWEET FB: blit %u %ux%u -> %ux%u stride=%u filter=%d rgba=%d fast=%d\\n\",\n"
                "\t\t\t    id, s->width, s->height, fWidth, fHeight, fRowBytes, fFilter, rgba, (int)directPacked);\n"
                "\t\ts->release();\n"
                "\t}\n"
                "\tif (wrote) {\n"
                "\t\tif (fBootScan && !directPacked) sweet_pack_bgr24(fRgbScratch,fSurfRowBytes,(uint8_t *)fPixels,fRowBytes,fWidth,fHeight);\n"
                "\t\tstatic unsigned commits;\n"
                "\t\tif (commits++<4) scanState(\"cpu-commit\");\n"
                "\t\tif (fBootScan) __asm__ volatile(\"dsb sy\" ::: \"memory\");\n"
                "\t\telse flush_dcache64((addr64_t)fPixels, (unsigned)((uint64_t)fHeight * fRowBytes), FALSE);\n"
                "\t\tscanFrom(fBootSrc, fBootStride);\n"
                "\t}",
            ),
        ],
    ),
    (
        "bsd/dev/BootEvidenceUtils.h",
        [
            # Vectorize sweet_pack_bgr24 to 4 pixels -> 3x 32-bit aligned stores to WC VRAM
            # (10x-15x faster than 6.2M single-byte stores on 1080x1920).
            (
                "    for (uint32_t y = 0; y < h; ++y) {\n"
                "        const uint8_t *s = src + (uint64_t)y * ss;\n"
                "        uint8_t *d = dst + (uint64_t)y * ds;\n"
                "        for (uint32_t x = 0; x < w; ++x) { d[3*x] = s[4*x]; d[3*x+1] = s[4*x+1]; d[3*x+2] = s[4*x+2]; }\n"
                "    }",
                "    for (uint32_t y = 0; y < h; ++y) {\n"
                "        const uint32_t *s32 = (const uint32_t *)(const void *)(src + (uint64_t)y * ss);\n"
                "        uint32_t *d32 = (uint32_t *)(void *)(dst + (uint64_t)y * ds);\n"
                "        uint32_t x = 0;\n"
                "        for (; x + 4 <= w; x += 4) {\n"
                "            uint32_t p0 = s32[0], p1 = s32[1], p2 = s32[2], p3 = s32[3];\n"
                "            d32[0] = (p0 & 0x00ffffffu) | (p1 << 24);\n"
                "            d32[1] = ((p1 >> 8) & 0x0000ffffu) | ((p2 & 0x0000ffffu) << 16);\n"
                "            d32[2] = ((p2 >> 16) & 0x000000ffu) | (p3 << 8);\n"
                "            s32 += 4;\n"
                "            d32 += 3;\n"
                "        }\n"
                "        const uint8_t *s = (const uint8_t *)s32;\n"
                "        uint8_t *d = (uint8_t *)d32;\n"
                "        for (; x < w; ++x) { d[0] = s[0]; d[1] = s[1]; d[2] = s[2]; s += 4; d += 3; }\n"
                "    }",
            ),
        ],
    ),
    (
        "iokit/Kernel/arm/SweetSurface.cpp",
        [
            # On 1080x1920 with GLES (sweetgl), backboardd/CoreAnimation requests
            # lossless-compressed ('b3a8', 2 planes) and 10-bit wide-color ('w30r')
            # swapchain surfaces and does NOT fall back when IOSurfaceCreate fails.
            # Downgrade those display formats to linear single-plane 8-bit 'BGRA'
            # so both Freedreno (sweetgl) and SweetFramebuffer scanout accept them.
            (
                "\ts->pixelFormat = sweet_dict_u32(props, \"IOSurfacePixelFormat\", 0);\n"
                "\ts->cacheMode = sweet_dict_u32(props, \"IOSurfaceCacheMode\", 0);\n"
                "\ts->offset = sweet_dict_u32(props, \"IOSurfaceOffset\", 0);\n"
                "\tif (s->width > SWEET_SURFACE_MAX_DIM || s->height > SWEET_SURFACE_MAX_DIM ||\n"
                "\t    s->bytesPerElement > 64 || s->elementWidth == 0 || s->elementHeight == 0) {\n"
                "\t\treturn kIOReturnBadArgument;\n"
                "\t}\n"
                "\ts->bytesPerRow = sweet_dict_u32(props, \"IOSurfaceBytesPerRow\",\n"
                "\t    sweet_row_bytes(s->width, s->elementWidth, s->bytesPerElement));\n"
                "\tif (s->bytesPerRow < (uint64_t)sweet_div_up(s->width, s->elementWidth) * s->bytesPerElement) {\n"
                "\t\treturn kIOReturnBadArgument;\n"
                "\t}\n"
                "\tend = (uint64_t)s->offset + (uint64_t)s->bytesPerRow * sweet_div_up(s->height, s->elementHeight);\n"
                "\n"
                "\tOSArray *planes = OSDynamicCast(OSArray, props->getObject(\"IOSurfacePlaneInfo\"));",
                "\ts->pixelFormat = sweet_dict_u32(props, \"IOSurfacePixelFormat\", 0);\n"
                "\tbool downgrade_bgra = (s->pixelFormat == 0x62336138u || s->pixelFormat == 0x62346138u ||\n"
                "\t    s->pixelFormat == 0x62366138u || s->pixelFormat == 0x26383838u ||\n"
                "\t    s->pixelFormat == 0x26383861u || s->pixelFormat == 0x26383872u ||\n"
                "\t    s->pixelFormat == 0x77333072u || s->pixelFormat == 0x77343061u ||\n"
                "\t    s->pixelFormat == 0x77333062u || s->pixelFormat == 0x26333072u ||\n"
                "\t    s->pixelFormat == 0x26343061u || s->pixelFormat == 0x62333072u ||\n"
                "\t    s->pixelFormat == 0x62343061u);\n"
                "\tif (downgrade_bgra) {\n"
                "\t\tstatic uint32_t downgrade_logged;\n"
                "\t\tif (downgrade_logged++ < 8)\n"
                "\t\t\tIOLog(\"SWEET SURF: downgrade fmt %#x -> BGRA (%ux%u)\\n\",\n"
                "\t\t\t    s->pixelFormat, s->width, s->height);\n"
                "\t\ts->pixelFormat = 0x42475241u;\n"
                "\t\ts->bytesPerElement = 4;\n"
                "\t\ts->elementWidth = 1;\n"
                "\t\ts->elementHeight = 1;\n"
                "\t}\n"
                "\ts->cacheMode = sweet_dict_u32(props, \"IOSurfaceCacheMode\", 0);\n"
                "\ts->offset = sweet_dict_u32(props, \"IOSurfaceOffset\", 0);\n"
                "\tif (s->width > SWEET_SURFACE_MAX_DIM || s->height > SWEET_SURFACE_MAX_DIM ||\n"
                "\t    s->bytesPerElement > 64 || s->elementWidth == 0 || s->elementHeight == 0) {\n"
                "\t\treturn kIOReturnBadArgument;\n"
                "\t}\n"
                "\ts->bytesPerRow = downgrade_bgra\n"
                "\t    ? sweet_row_bytes(s->width, 1, 4)\n"
                "\t    : sweet_dict_u32(props, \"IOSurfaceBytesPerRow\",\n"
                "\t          sweet_row_bytes(s->width, s->elementWidth, s->bytesPerElement));\n"
                "\tif (s->bytesPerRow < (uint64_t)sweet_div_up(s->width, s->elementWidth) * s->bytesPerElement) {\n"
                "\t\treturn kIOReturnBadArgument;\n"
                "\t}\n"
                "\tend = (uint64_t)s->offset + (uint64_t)s->bytesPerRow * sweet_div_up(s->height, s->elementHeight);\n"
                "\n"
                "\tOSArray *planes = downgrade_bgra ? NULL : OSDynamicCast(OSArray, props->getObject(\"IOSurfacePlaneInfo\"));",
            ),
            # Silence 2,000+ lines/sec IOLog serial storm from hot backboardd sel6 / create failures.
            (
                "\tif (ret != kIOReturnSuccess || sweet_surface_creates_logged < 64) {",
                "\tif (sweet_surface_creates_logged < 24) {",
            ),
            (
                "\t\tIOLog(\"SWEET SURF: sel6 id=%u port=%#x in=%u -> %#x\\n\",\n"
                "\t\t    (uint32_t)arg0, name, args->scalarInputCount,\n"
                "\t\t    name != 0 ? kIOReturnSuccess : kIOReturnNotFound);",
                "\t\tstatic uint32_t sel6_logged;\n"
                "\t\tif (sel6_logged++ < 8)\n"
                "\t\t\tIOLog(\"SWEET SURF: sel6 id=%u port=%#x in=%u -> %#x\\n\",\n"
                "\t\t\t    (uint32_t)arg0, name, args->scalarInputCount,\n"
                "\t\t\t    name != 0 ? kIOReturnSuccess : kIOReturnNotFound);",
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
    (
        "bsd/kern/bsd_init.c",
        [
            (
                "#include <sys/vnode_internal.h>\n",
                "#include <sys/fcntl.h>\n#include <sys/vnode_internal.h>\n",
            ),
            (
                "#if defined(SWEET)\n"
                "\t{ extern void sweet_glram_mount(void); sweet_glram_mount(); }\n"
                "#endif\n",
                "#if defined(SWEET)\n"
                "\t{ extern void sweet_glram_mount(void); sweet_glram_mount(); }\n"
                "\t{\n"
                "\t\textern boolean_t PE_parse_boot_argn(const char *, void *, int);\n"
                "\t\textern int unlink1(vfs_context_t, vnode_t, user_addr_t, enum uio_seg, int);\n"
                "\t\tint fixmig = 0;\n"
                "\t\tif (PE_parse_boot_argn(\"sweetfixmig\", &fixmig, (int)sizeof(fixmig)) && fixmig != 0) {\n"
                "\t\t\tstatic char mig_plist[] =\n"
                "\t\t\t    \"<?xml version=\\\"1.0\\\" encoding=\\\"UTF-8\\\"?>\\n\"\n"
                "\t\t\t    \"<!DOCTYPE plist PUBLIC \\\"-//Apple//DTD PLIST 1.0//EN\\\" \\\"http://www.apple.com/DTDs/PropertyList-1.0.dtd\\\">\\n\"\n"
                "\t\t\t    \"<plist version=\\\"1.0\\\">\\n\"\n"
                "\t\t\t    \"<dict>\\n\"\n"
                "\t\t\t    \"\\t<key>DMUserDataDisposition</key>\\n\"\n"
                "\t\t\t    \"\\t<dict>\\n\"\n"
                "\t\t\t    \"\\t\\t<key>SyntheticDidUpgrade</key>\\n\"\n"
                "\t\t\t    \"\\t\\t<false/>\\n\"\n"
                "\t\t\t    \"\\t\\t<key>buildVersion</key>\\n\"\n"
                "\t\t\t    \"\\t\\t<string>20H392</string>\\n\"\n"
                "\t\t\t    \"\\t</dict>\\n\"\n"
                "\t\t\t    \"\\t<key>LastSystemVersion</key>\\n\"\n"
                "\t\t\t    \"\\t<string>20H392</string>\\n\"\n"
                "\t\t\t    \"</dict>\\n\"\n"
                "\t\t\t    \"</plist>\\n\";\n"
                "\t\t\tvfs_context_t ctx = vfs_context_kernel();\n"
                "\t\t\tvnode_t vp = NULLVP;\n"
                "\t\t\tint merr = vnode_open(\"/private/var/mobile/Library/Preferences/com.apple.migration.plist\",\n"
                "\t\t\t    FWRITE | O_CREAT | O_TRUNC, 0600, 0, &vp, ctx);\n"
                "\t\t\tif (merr == 0 && vp != NULLVP) {\n"
                "\t\t\t\tint resid = 0;\n"
                "\t\t\t\tmerr = vn_rdwr(UIO_WRITE, vp, (caddr_t)mig_plist,\n"
                "\t\t\t\t    (int)(sizeof(mig_plist) - 1), 0, UIO_SYSSPACE, IO_SYNC,\n"
                "\t\t\t\t    vfs_context_ucred(ctx), &resid, kernproc);\n"
                "\t\t\t\tstruct vnode_attr va;\n"
                "\t\t\t\tbzero(&va, sizeof(va));\n"
                "\t\t\t\tVATTR_INIT(&va);\n"
                "\t\t\t\tVATTR_SET(&va, va_uid, 501);\n"
                "\t\t\t\tVATTR_SET(&va, va_gid, 501);\n"
                "\t\t\t\tVATTR_SET(&va, va_mode, 0600);\n"
                "\t\t\t\tint aerr = vnode_setattr(vp, &va, ctx);\n"
                "\t\t\t\tint ferr = VNOP_FSYNC(vp, MNT_WAIT, ctx);\n"
                "\t\t\t\t(void)vnode_close(vp, FWRITE, ctx);\n"
                "\t\t\t\tstatic char mig_sentinel[] = \"/private/var/datamigrator/migrate\";\n"
                "\t\t\t\tint uerr = unlink1(ctx, NULLVP,\n"
                "\t\t\t\t    CAST_USER_ADDR_T(mig_sentinel), UIO_SYSSPACE, 0);\n"
                "\t\t\t\tprintf(\"SWEET MIG: seeded com.apple.migration.plist err=%d resid=%d attr=%d fsync=%d unlink=%d\\n\",\n"
                "\t\t\t\t    merr, resid, aerr, ferr, uerr);\n"
                "\t\t\t} else {\n"
                "\t\t\t\tprintf(\"SWEET MIG: vnode_open failed err=%d\\n\", merr);\n"
                "\t\t\t}\n"
                "\t\t}\n"
                "\t}\n"
                "#endif\n",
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
