/*
 * Stage 2: G8341 (poplar) SWEETXNU iBoot-style loader.
 *
 * Adapted from ios-xperia-xz1c/shim/loader.c for G8341 1080x1920 BGR888.
 * Finds the "SWEETXNU" payload in the ABL ramdisk, copies all Mach-O segments
 * to phys_base + (vmaddr - virt_base), places poplar.adt and boot_args behind
 * the kernel, installs pre-VBAR exception handlers, arms the WDT safety leash,
 * and jumps to XNU entry_pa with MMU/caches off and x0 = boot_args_pa.
 */
#include <stdint.h>
#include "console.h"
#include "fdt.h"
#include "gpu.h"
#include "loader.h"
#include "wdt.h"

#define BOOT_LINE_LENGTH	608
#define PAGE_16K		0x4000UL

int spmi_find_apid(uint16_t ppid);
int spmi_write_apid(int apid, uint16_t addr, uint8_t val);

struct payload_seg {
	uint64_t vmaddr, vmsize, file_off, file_size;
};

struct payload {
	char magic[8];
	uint32_t version, nsegs;
	uint64_t virt_base, entry_va, adt_off, adt_size, kernel_end;
	uint64_t phys_base, mem_size;
	char cmdline[BOOT_LINE_LENGTH];
	struct payload_seg segs[];
};

/* pexpert/pexpert/arm64/boot.h, Revision/Version 2 */
struct boot_video {
	uint64_t v_baseAddr, v_display, v_rowBytes, v_width, v_height, v_depth;
};

struct boot_args {
	uint16_t Revision, Version;
	uint64_t virtBase, physBase, memSize, topOfKernelData;
	struct boot_video Video;
	uint32_t machineType;
	uint64_t deviceTreeP;
	uint32_t deviceTreeLength;
	char CommandLine[BOOT_LINE_LENGTH];
	uint64_t bootFlags, memSizeActual;
};

_Static_assert(__builtin_offsetof(struct payload, segs) == 0x2a8, "payload header layout");
_Static_assert(__builtin_offsetof(struct boot_args, Video) == 40, "boot_args layout");
_Static_assert(__builtin_offsetof(struct boot_args, CommandLine) == 108, "boot_args layout");
_Static_assert(sizeof(struct boot_args) == 736, "boot_args layout");

/* MMU off: everything is Device memory, so copy in aligned 8-byte words. */
static void copy64(uintptr_t dst, uintptr_t src, uint64_t n)
{
	volatile uint64_t *d = (volatile uint64_t *)dst;
	volatile const uint64_t *s = (volatile const uint64_t *)src;
	for (uint64_t i = 0; i < (n + 7) / 8; i++)
		d[i] = s[i];
}

static void zero64(uintptr_t dst, uint64_t n)
{
	volatile uint64_t *d = (volatile uint64_t *)dst;
	for (uint64_t i = 0; i < n / 8; i++)
		d[i] = 0;
}

static int magic_ok(const char *m)
{
	static const char want[] = "SWEETXNU";
	for (int i = 0; i < 8; i++)
		if (m[i] != want[i])
			return 0;
	return 1;
}

typedef void (*xnu_entry_t)(uint64_t boot_args_pa);

const char *loader_boot(uintptr_t dtb)
{
	uint64_t rd_start, rd_end;
	int pon_apid = spmi_find_apid(0x0008);
	if (pon_apid < 0)
		pon_apid = 4;

#define RR_MARK(x) do { \
		spmi_write_apid(pon_apid, 0x8e, (uint8_t)((x) & 0xff)); \
		*(volatile uint32_t *)0x146bf764UL = (x); \
		*(volatile uint32_t *)0x146bfb14UL = 0xdeadd00dU; \
		__asm__ volatile("dsb sy" ::: "memory"); \
	} while (0)

	if (!fdt_chosen_u64(dtb, "linux,initrd-start", &rd_start) ||
	    !fdt_chosen_u64(dtb, "linux,initrd-end", &rd_end))
		return "no initrd in /chosen";
	con_hex2("INITRD", "lo=", (uint32_t)rd_start, "hi=", (uint32_t)rd_end);

	const struct payload *p = (const struct payload *)rd_start;
	if (!magic_ok(p->magic))
		return "no SWEETXNU payload";
	if (p->version != 1 || (p->adt_off & 7) || (rd_start & 7))
		return "bad payload header";

	uint64_t pa_of_va_base = p->phys_base - p->virt_base;	/* pa = va + this */
	con_hex2("PHYS", "base=", (uint32_t)(p->phys_base >> 12), "sz4k=", (uint32_t)(p->mem_size >> 12));
	con_hex("VIRT", p->virt_base);
	con_hex("ENTRY", p->entry_va);

	/* The payload must not overlap where the kernel goes. */
	if (rd_end > p->phys_base && rd_start < p->phys_base + p->mem_size)
		return "ramdisk overlaps kernel memory";

	for (uint32_t i = 0; i < p->nsegs; i++) {
		const struct payload_seg *s = &p->segs[i];
		uintptr_t dst = s->vmaddr + pa_of_va_base;
		copy64(dst, rd_start + s->file_off, s->file_size);
		if (s->vmsize > s->file_size)
			zero64(dst + ((s->file_size + 7) & ~7UL), s->vmsize - ((s->file_size + 7) & ~7UL));
	}
	con_hex2("SEGS", "n=", p->nsegs, "end4k=", (uint32_t)((p->kernel_end + pa_of_va_base) >> 12));

	/* ADT, then boot_args, behind the kernel; everything below topOfKernelData is ours. */
	uintptr_t adt_pa = p->kernel_end + pa_of_va_base;
	copy64(adt_pa, rd_start + p->adt_off, p->adt_size);
	uintptr_t ba_pa = (adt_pa + p->adt_size + PAGE_16K - 1) & ~(PAGE_16K - 1);
	uintptr_t top = ba_pa + PAGE_16K;

	zero64(ba_pa, PAGE_16K);
	volatile struct boot_args *ba = (volatile struct boot_args *)ba_pa;
	ba->Revision = 2;
	ba->Version = 2;
	ba->virtBase = p->virt_base;
	ba->physBase = p->phys_base;
	ba->memSize = p->mem_size;
	ba->topOfKernelData = top;
	ba->Video.v_baseAddr = (uint64_t)(uintptr_t)con_fb;
	ba->Video.v_display = 1;
	ba->Video.v_rowBytes = (uint64_t)con_stride;
	ba->Video.v_width = (uint64_t)con_w;
	ba->Video.v_height = (uint64_t)con_h;
	ba->Video.v_depth = 24;	/* G8341 BGR888: 1080 * 3 = 3240 B/line */
	ba->deviceTreeP = adt_pa - pa_of_va_base;	/* xnu reads it with MMU on (VA) */
	ba->deviceTreeLength = (uint32_t)p->adt_size;
	for (int i = 0; i < BOOT_LINE_LENGTH; i++)
		ba->CommandLine[i] = p->cmdline[i];
	ba->memSizeActual = p->mem_size;
	con_hex2("BOOTARG", "pa4k=", (uint32_t)(ba_pa >> 12), "top4k=", (uint32_t)(top >> 12));

	/* Platform-stage Adreno 540 handoff, gated inside gpu.c by shimgpu=1
	 * or any sweetgpu=/sweetgpuplan= boot argument. */
	shim_gpu_probe(p, adt_pa);

	uintptr_t entry_pa = p->entry_va + pa_of_va_base;
	con_hex("JUMP", entry_pa);
	con_str("XNU", "jumping in 2s (fbcon clears screen)");

	/* Brief 2s hold so the user can visually confirm shim output before XNU clears FB */
	{
		uint64_t f, t0, t;
		__asm__ volatile("mrs %0, cntfrq_el0" : "=r"(f));
		if (!f)
			f = 19200000;
		__asm__ volatile("mrs %0, cntpct_el0" : "=r"(t0));
		do {
			__asm__ volatile("mrs %0, cntpct_el0" : "=r"(t));
		} while (t - t0 < f * 2);
	}

	/* 1) Verify first 64 words at entry_pa match source segment */
	RR_MARK(0x7766D010);
	{
		const uint32_t *src = 0;
		for (uint32_t i = 0; i < p->nsegs; i++) {
			const struct payload_seg *s = &p->segs[i];
			uintptr_t lo = s->vmaddr + pa_of_va_base;
			if (entry_pa >= lo && entry_pa + 4 <= lo + s->file_size) {
				src = (const uint32_t *)(rd_start + s->file_off + (entry_pa - lo));
				break;
			}
		}
		uint32_t bad = src ? 0 : 0xff;
		for (uint32_t i = 0; src && i < 64; i++) {
			if (((volatile uint32_t *)entry_pa)[i] != src[i]) {
				bad = i + 1;
				break;
			}
		}
		if (bad) {
			con_hex("BADENT", bad);
			RR_MARK(0x7766D000 | bad);
			wdt_arm(5, 6);
			for (;;)
				__asm__ volatile("wfe");
		}
	}

	/* 2) FB band probe within 1080x1920 stride */
	RR_MARK(0x7766D011);
	*(volatile uint32_t *)((uintptr_t)con_fb + (uint64_t)(con_h - 32) * (uint64_t)con_stride) = 0x00ff00ff;
	__asm__ volatile("dsb sy" ::: "memory");
	RR_MARK(0x7766D012);

	/* 3) Unlock OS debug lock before entering start_first_cpu */
	RR_MARK(0x7766D013);
	__asm__ volatile("msr OSLAR_EL1, xzr" ::: "memory");
	RR_MARK(0x7766D014);

	/* 4) Install pre-VBAR exception table for early kernel window */
	{
		extern char vectors2[];
		uint64_t cel;
		__asm__ volatile("mrs %0, CurrentEL" : "=r"(cel));
		__asm__ volatile("msr VBAR_EL1, %0" :: "r"(vectors2));
		if (cel >= (2u << 2))
			__asm__ volatile("msr VBAR_EL2, %0" :: "r"(vectors2));
		__asm__ volatile("dsb sy; isb" ::: "memory");
	}
	RR_MARK(0x7766D017);

	/* 5) Handoff mark + I-cache flush + 65s WDT safety leash */
	RR_MARK(0x77665502);
	__asm__ volatile("dsb sy; ic iallu; dsb sy; isb" ::: "memory");
	wdt_arm(60, 65);
	((xnu_entry_t)entry_pa)(ba_pa);
	return "xnu returned";
}
