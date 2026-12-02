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
            # Publish IOMFBDisplayRefresh (60 Hz) + DisplayWidth/Height + DPTimingModeId
            # (matching MiniIOMobileFramebuffer.cpp) so CoreAnimation/backboardd knows
            # the display is 60 Hz instead of falling back to a ~120ms timer.
            (
                "\tsetProperty(kIOUserClientClassKey, \"IOMobileFramebufferUserClient\");\n"
                "\tsetProperty(\"external\", false);\n"
                "\tsetProperty(\"DisplayPipePlaneBaseAlignment\", 64ULL, 32);\n"
                "\tregisterService();",
                "\tsetProperty(kIOUserClientClassKey, \"IOMobileFramebufferUserClient\");\n"
                "\tsetProperty(\"external\", false);\n"
                "\tsetProperty(\"DisplayPipePlaneBaseAlignment\", 64ULL, 32);\n"
                "\tsetProperty(\"DisplayWidth\", (uint64_t)fLogicalW, 32);\n"
                "\tsetProperty(\"DisplayHeight\", (uint64_t)fLogicalH, 32);\n"
                "\tsetProperty(\"DPTimingModeId\", 1ULL, 32);\n"
                "\t{\n"
                "\t\tOSDictionary *refresh = OSDictionary::withCapacity(6);\n"
                "\t\tif (refresh != NULL) {\n"
                "\t\t\tuint32_t effHz = 60 / fFlushTicks;\n"
                "\t\t\tif (effHz == 0) effHz = 60;\n"
                "\t\t\tuint64_t intervalQ32 = (1ULL << 32) / effHz;\n"
                "\t\t\tuint64_t frameTicks = fVsyncInterval * fFlushTicks;\n"
                "\t\t\tOSNumber *n;\n"
                "\t\t\tif ((n = OSNumber::withNumber(intervalQ32, 64)) != NULL) {\n"
                "\t\t\t\trefresh->setObject(\"displayMinRefreshInterval\", n);\n"
                "\t\t\t\trefresh->setObject(\"displayMaxRefreshInterval\", n);\n"
                "\t\t\t\tn->release();\n"
                "\t\t\t}\n"
                "\t\t\tif ((n = OSNumber::withNumber(frameTicks, 64)) != NULL) {\n"
                "\t\t\t\trefresh->setObject(\"displayMinRefreshIntervalMachTime\", n);\n"
                "\t\t\t\trefresh->setObject(\"displayMaxRefreshIntervalMachTime\", n);\n"
                "\t\t\t\tn->release();\n"
                "\t\t\t}\n"
                "\t\t\tif ((n = OSNumber::withNumber(0ULL, 64)) != NULL) {\n"
                "\t\t\t\trefresh->setObject(\"displayRefreshStep\", n);\n"
                "\t\t\t\trefresh->setObject(\"displayRefreshStepMachTime\", n);\n"
                "\t\t\t\tn->release();\n"
                "\t\t\t}\n"
                "\t\t\tsetProperty(\"IOMFBDisplayRefresh\", refresh);\n"
                "\t\t\trefresh->release();\n"
                "\t\t}\n"
                "\t}\n"
                "\tregisterService();",
            ),
            # Implement sel 77 (GetCurrentAbsoluteTime) and sel 79 block 0x40 (current mode IDs).
            (
                "\tcase 57:\n"
                "\t\tout[0] = sweet_surface_port_in_task(fFB->fSurface, fTask);\n"
                "\t\toutCount = 1;\n"
                "\t\tIOLog(\"SWEET FB: sel57 default surface port -> %#llx\\n\",\n"
                "\t\t    (unsigned long long)out[0]);\n"
                "\t\tbreak;",
                "\tcase 57:\n"
                "\t\tout[0] = sweet_surface_port_in_task(fFB->fSurface, fTask);\n"
                "\t\toutCount = 1;\n"
                "\t\tIOLog(\"SWEET FB: sel57 default surface port -> %#llx\\n\",\n"
                "\t\t    (unsigned long long)out[0]);\n"
                "\t\tbreak;\n"
                "\tcase 77:\n"
                "\t\tout[0] = mach_absolute_time();\n"
                "\t\toutCount = 1;\n"
                "\t\tbreak;\n"
                "\tcase 79:\n"
                "\t\tif (args->structureOutputDescriptor == NULL && args->structureOutput != NULL) {\n"
                "\t\t\tbzero(args->structureOutput, args->structureOutputSize);\n"
                "\t\t\tif (args->scalarInputCount >= 1 && args->scalarInput[0] == 0x40 &&\n"
                "\t\t\t    args->structureOutputSize >= 12) {\n"
                "\t\t\t\tuint32_t ids[2] = { 1u, 1u };\n"
                "\t\t\t\tmemcpy((uint8_t *)args->structureOutput + 4, ids, sizeof(ids));\n"
                "\t\t\t}\n"
                "\t\t}\n"
                "\t\tbreak;",
            ),
            (
                "\tif (args->structureOutputDescriptor == NULL && args->structureOutput != NULL) {\n"
                "\t\tbzero(args->structureOutput, args->structureOutputSize);\n"
                "\t}",
                "\tif (selector != 79 && args->structureOutputDescriptor == NULL && args->structureOutput != NULL) {\n"
                "\t\tbzero(args->structureOutput, args->structureOutputSize);\n"
                "\t}",
            ),
            # Preserve fDirectMode under fBootScan so sweetfb_direct=1 can opt into
            # zero-copy G8341 video-mode MDP VIG0 BGRA8888 scanout after boot.
            (
                "\t\tfDirectMode=0;\n"
                "\t\tIOLog(\"SWEET FB: preserve RGB888 boot scan pa=%#llx stride=%u kick=%d\\n\",fPhys,fRowBytes,fKick);",
                "\t\tIOLog(\"SWEET FB: preserve RGB888 boot scan pa=%#llx stride=%u kick=%d direct=%d\\n\",fPhys,fRowBytes,fKick,fDirectMode);",
            ),
            # Forward-declare sweet_fb_swap_count above vsyncFired so the 5s profiler can read it.
            (
                "static uint64_t sweet_fb_swap_count;\n",
                "/* sweet_fb_swap_count moved above vsyncFired */\n",
            ),
            (
                "void\nAppleCLCD::vsyncFired(OSObject *owner, IOTimerEventSource *sender)",
                "static uint64_t sweet_fb_swap_count;\n\nvoid\nAppleCLCD::vsyncFired(OSObject *owner, IOTimerEventSource *sender)",
            ),
            # 5-second microsecond profiler for vsync rate, swap rate, and present() duration.
            (
                "\tif (rec != NULL) {\n"
                "\t\tfb->present(rec);\n"
                "\t\tIOFreeData(rec, SWEET_FB_SWAP_REC_SIZE);\n"
                "\t}",
                "\tstatic uint64_t p_win, p_vsync, p_pres, p_sum_ns, p_max_ns, p_last_swaps;\n"
                "\tp_vsync++;\n"
                "\tif (rec != NULL) {\n"
                "\t\tuint64_t t0 = mach_absolute_time();\n"
                "\t\tfb->present(rec);\n"
                "\t\tuint64_t dt_ns = 0;\n"
                "\t\tabsolutetime_to_nanoseconds(mach_absolute_time() - t0, &dt_ns);\n"
                "\t\tp_pres++;\n"
                "\t\tp_sum_ns += dt_ns;\n"
                "\t\tif (dt_ns > p_max_ns) p_max_ns = dt_ns;\n"
                "\t\tIOFreeData(rec, SWEET_FB_SWAP_REC_SIZE);\n"
                "\t}\n"
                "\t{\n"
                "\t\tuint64_t now2 = mach_absolute_time();\n"
                "\t\tif (p_win == 0) {\n"
                "\t\t\tp_win = now2;\n"
                "\t\t\tp_last_swaps = sweet_fb_swap_count;\n"
                "\t\t} else {\n"
                "\t\t\tuint64_t span_ns = 0;\n"
                "\t\t\tabsolutetime_to_nanoseconds(now2 - p_win, &span_ns);\n"
                "\t\t\tif (span_ns >= 5000000000ull) {\n"
                "\t\t\t\tuint64_t ds = sweet_fb_swap_count - p_last_swaps;\n"
                "\t\t\t\tuint64_t avg_us = p_pres ? (p_sum_ns / p_pres / 1000ull) : 0;\n"
                "\t\t\t\tIOLog(\"SWEET FB: prof 5s vsync=%llu swaps=%llu pres=%llu avg=%lluus max=%lluus direct=%d\\n\",\n"
                "\t\t\t\t    (unsigned long long)p_vsync, (unsigned long long)ds,\n"
                "\t\t\t\t    (unsigned long long)p_pres, (unsigned long long)avg_us,\n"
                "\t\t\t\t    (unsigned long long)(p_max_ns / 1000ull), fb->fDirectMode);\n"
                "\t\t\t\tp_win = now2;\n"
                "\t\t\t\tp_last_swaps = sweet_fb_swap_count;\n"
                "\t\t\t\tp_vsync = p_pres = p_sum_ns = p_max_ns = 0;\n"
                "\t\t\t}\n"
                "\t\t}\n"
                "\t}",
            ),
            # Enable zero-copy G8341 video-mode MDP VIG0 directPresent for sweetfb_direct=1
            # (accepts b3a8/w30r + preserves Sony op=0x80000000 + video-mode CTL flush only).
            (
                "\tif (fBootScan) return false;\n"
                "\tif (fVig0 == NULL || fCtl0 == NULL || (fDirectMode != 1 && fDirectMode != 2) ||",
                "\tif (fBootScan && fDirectMode != 1) return false;\n"
                "\tif (fVig0 == NULL || fCtl0 == NULL || (fDirectMode != 1 && fDirectMode != 2) ||",
            ),
            (
                "\tif (full && s->scanoutPhys && s->bytesPerElement == 4 && s->planeCount <= 1 &&\n"
                "\t    s->elementWidth == 1 && s->elementHeight == 1 && s->memory &&\n"
                "\t    (s->pixelFormat == SWEET_FB_FORMAT_BGRA || s->pixelFormat == 0x52474241u) &&",
                "\tbool is_b3a8_d = (s->pixelFormat == 0x62336138u || s->pixelFormat == 0x77333072u);\n"
                "\tif (full && s->scanoutPhys && s->bytesPerElement == 4 && (s->planeCount <= 1 || is_b3a8_d) &&\n"
                "\t    s->elementWidth == 1 && s->elementHeight == 1 && s->memory &&\n"
                "\t    (s->pixelFormat == SWEET_FB_FORMAT_BGRA || is_b3a8_d || s->pixelFormat == 0x52474241u) &&",
            ),
            (
                "\t\t\t} else if (s->pixelFormat == SWEET_FB_FORMAT_BGRA && fXform == 0) {\n"
                "\t\t\t\tuint32_t ox = (s->width - fWidth) / 2, oy = (s->height - fHeight) / 2;\n"
                "\t\t\t\tuint64_t pa = base + (uint64_t)oy * s->bytesPerRow + (uint64_t)ox * 4;\n"
                "\t\t\t\tif (!(pa & 15)) { scanFrom(pa, s->bytesPerRow); ok = true; }\n"
                "\t\t\t}",
                "\t\t\t} else if ((s->pixelFormat == SWEET_FB_FORMAT_BGRA || is_b3a8_d) && fXform == 0) {\n"
                "\t\t\t\tuint32_t ox = (s->width - fWidth) / 2, oy = (s->height - fHeight) / 2;\n"
                "\t\t\t\tuint64_t pa = base + (uint64_t)oy * s->bytesPerRow + (uint64_t)ox * 4;\n"
                "\t\t\t\tif (!(pa & 15)) {\n"
                "\t\t\t\t\tif (fBootScan) {\n"
                "\t\t\t\t\t\tfVig0[0x00 / 4] = fVig0[0x04 / 4] = (fHeight << 16) | fWidth;\n"
                "\t\t\t\t\t\tfVig0[0x08 / 4] = 0;\n"
                "\t\t\t\t\t\tfVig0[0x0c / 4] = (fHeight << 16) | fWidth;\n"
                "\t\t\t\t\t\tfVig0[0x10 / 4] = 0;\n"
                "\t\t\t\t\t\tfVig0[0x14 / 4] = (uint32_t)pa;\n"
                "\t\t\t\t\t\tfVig0[0x24 / 4] = s->bytesPerRow;\n"
                "\t\t\t\t\t\tfVig0[0x30 / 4] = 0x236ffu;\n"
                "\t\t\t\t\t\tfVig0[0x34 / 4] = 0x03020001u;\n"
                "\t\t\t\t\t\tfVig0[0x38 / 4] = 0x80000000u;\n"
                "\t\t\t\t\t\t__asm__ volatile(\"dsb sy\" ::: \"memory\");\n"
                "\t\t\t\t\t\tfCtl0[0x18 / 4] = 0x20001u;\n"
                "\t\t\t\t\t\tIOLockLock(fScanLock);\n"
                "\t\t\t\t\t\tfScanPhys = pa; fScanStride = s->bytesPerRow; fScanScaled = false;\n"
                "\t\t\t\t\t\tIOLockUnlock(fScanLock);\n"
                "\t\t\t\t\t} else {\n"
                "\t\t\t\t\t\tscanFrom(pa, s->bytesPerRow);\n"
                "\t\t\t\t\t}\n"
                "\t\t\t\t\tok = true;\n"
                "\t\t\t\t}\n"
                "\t\t\t}",
            ),
            # Fuse full-screen 1:1 bootscan blit directly from GPU BGRA surface -> WC VRAM
            # (eliminating 8.3 MB fRgbScratch double-copy + 6.2 MB dcache clean on WC memory).
            (
                "\tbool wrote = false;\n",
                "\tbool wrote = false;\n"
                "\tbool directPacked = false;\n",
            ),
            (
                "\t\tif (!src || !s->memory || s->bytesPerElement != 4 || s->planeCount > 1 ||",
                "\t\tbool is_b3a8 = (s->pixelFormat == 0x62336138u || s->pixelFormat == 0x77333072u);\n"
                "\t\tif (!src || !s->memory || s->bytesPerElement != 4 || (s->planeCount > 1 && !is_b3a8) ||",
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
                "\t\tif (s->pixelFormat == SWEET_FB_FORMAT_BGRA || is_b3a8 || rgba || s->pixelFormat == 0) {\n"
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
            # Vectorize sweet_pack_bgr24 to 8 pixels -> 3x 64-bit aligned stores to WC VRAM
            # (maximum ARM64 Write-Combine burst throughput on 1080x1920, 1080 % 8 == 0).
            (
                "    for (uint32_t y = 0; y < h; ++y) {\n"
                "        const uint8_t *s = src + (uint64_t)y * ss;\n"
                "        uint8_t *d = dst + (uint64_t)y * ds;\n"
                "        for (uint32_t x = 0; x < w; ++x) { d[3*x] = s[4*x]; d[3*x+1] = s[4*x+1]; d[3*x+2] = s[4*x+2]; }\n"
                "    }",
                "    for (uint32_t y = 0; y < h; ++y) {\n"
                "        const uint32_t *s32 = (const uint32_t *)(const void *)(src + (uint64_t)y * ss);\n"
                "        uint8_t *dp = dst + (uint64_t)y * ds;\n"
                "        uint32_t x = 0;\n"
                "        if (((uintptr_t)dp & 7u) == 0u) {\n"
                "            uint64_t *d64 = (uint64_t *)(void *)dp;\n"
                "            for (; x + 8 <= w; x += 8) {\n"
                "                uint64_t p0 = s32[0], p1 = s32[1], p2 = s32[2], p3 = s32[3];\n"
                "                uint64_t p4 = s32[4], p5 = s32[5], p6 = s32[6], p7 = s32[7];\n"
                "                d64[0] = (p0 & 0xffffffull) | ((p1 & 0xffffffull) << 24) | ((p2 & 0xffffull) << 48);\n"
                "                d64[1] = ((p2 >> 16) & 0xffull) | ((p3 & 0xffffffull) << 8) | ((p4 & 0xffffffull) << 32) | ((p5 & 0xffull) << 56);\n"
                "                d64[2] = ((p5 >> 8) & 0xffffull) | ((p6 & 0xffffffull) << 16) | ((p7 & 0xffffffull) << 40);\n"
                "                s32 += 8;\n"
                "                d64 += 3;\n"
                "            }\n"
                "            dp = (uint8_t *)d64;\n"
                "        }\n"
                "        const uint8_t *s = (const uint8_t *)s32;\n"
                "        for (; x < w; ++x) { dp[0] = s[0]; dp[1] = s[1]; dp[2] = s[2]; s += 4; dp += 3; }\n"
                "    }",
            ),
        ],
    ),
    (
        "iokit/Kernel/arm/SweetKeyStore.cpp",
        [
            # Rate-limit hot SWEET AKS IOLog (~100 lines/sec during UI interaction).
            (
                "\tchar name[32];\n"
                "\tproc_selfname(name, sizeof(name));\n"
                "\tIOLog(\"SWEET AKS: %s sel %u arg0 %llu in %u/%u out %u/%u -> 0x%x\\n\", name, selector,\n"
                "\t    arg0, in_scalars, in_struct, out_scalars, out_struct, ret);",
                "\tstatic uint32_t aks_logged;\n"
                "\tif (aks_logged++ < 16) {\n"
                "\t\tchar name[32];\n"
                "\t\tproc_selfname(name, sizeof(name));\n"
                "\t\tIOLog(\"SWEET AKS: %s sel %u arg0 %llu in %u/%u out %u/%u -> 0x%x\\n\", name, selector,\n"
                "\t\t    arg0, in_scalars, in_struct, out_scalars, out_struct, ret);\n"
                "\t}",
            ),
        ],
    ),
    (
        "iokit/Kernel/arm/SweetSurface.cpp",
        [
            # Keep b3a8/w30r metadata untouched so backboardd's swapchain pool reuses
            # 2-3 surfaces instead of thrashing 77x/12s (sweetgl + SweetFramebuffer
            # now accept b3a8/w30r natively as linear BGRA8).
            # Silence hot IOLog serial storms from backboardd sel6 / sel 5,9,27,34 / create.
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
            (
                "\t\tif (selector == 5 || selector == 9 || selector == 27 || selector == 34) {\n"
                "\t\t\tIOLog(\"SWEET SURF: sel %u in=%u a0=%#llx a1=%#llx inbytes=%u\\n\",",
                "\t\tstatic uint32_t sel_misc_logged;\n"
                "\t\tif ((selector == 5 || selector == 9 || selector == 27 || selector == 34) && sel_misc_logged++ < 8) {\n"
                "\t\t\tIOLog(\"SWEET SURF: sel %u in=%u a0=%#llx a1=%#llx inbytes=%u\\n\",",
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
