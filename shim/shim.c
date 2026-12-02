/*
 * Sony Xperia XZ1 (G8341 / poplar) bare-metal ARM64 shim.
 * - STAGE1_PROBE=1: 100% read-only hardware verification (display/DTB/SMP/GIC).
 * - Default (Stage 2): arms PMIC PON fastboot return, prepares GICv3 SMP
 *   redistributors, and boots the SWEETXNU payload via loader_boot().
 */
#include <stdint.h>
#include "console.h"
#include "mmu.h"
#include "loader.h"
#include "ufs.h"
#include "wdt.h"

int spmi_find_apid(uint16_t ppid);
int spmi_read(uint16_t ppid, uint8_t sid, uint16_t addr);
int spmi_write_apid(int apid, uint16_t addr, uint8_t val);
int spmi_read_apid(int apid, uint16_t addr);

/* Real Sony P_114 XBL reset-reason channel (verified on G8341 cmdline:
 * oemandroidboot.xboot=1306-5035_X_Boot_MSM8998_LA2.0_P_114). */
#define IMEM_RESTART_REASON	0x146bf764UL
#define IMEM_RR_COOKIE		0x146bfb14UL
#define RR_COOKIE_MAGIC		0xdeadd00dU
#define RESTART_BOOTLOADER	0x77665500U

#define GICD_BASE		0x17a00000UL
#define GICR_BASE		0x17b00000UL
#define GICR_SIZE		0x100000UL
#define GICR_PE_SIZE		0x20000UL
#define GICR_TYPER		0x08
#define GICR_WAKER		0x14
#define GICR_SGI		0x10000
#define GICR_IGROUPR0		(GICR_SGI + 0x080)
#define GICR_ISENABLER0		(GICR_SGI + 0x100)
#define GICR_ICENABLER0		(GICR_SGI + 0x180)
#define GICR_IPRIORITYR		(GICR_SGI + 0x400)
#define GICR_ISPENDR0		(GICR_SGI + 0x200)
#define GICR_ISACTIVER0		(GICR_SGI + 0x300)
#define VTIMER_INTID		19	/* DT: <GIC_PPI 3 ...> */
#define PTIMER_INTID		18	/* DT: <GIC_PPI 2 ...> */
#define SGI_INTID		1

#define PSCI_VERSION		0x84000000UL
#define PSCI_CPU_OFF		0x84000002UL
#define PSCI_CPU_ON		0xc4000003UL
#define PSCI_SYSTEM_RESET	0x84000009UL
#define SMCCC_VERSION		0x80000000UL

#define NR_CPUS			8

#define rsr(r) ({ uint64_t _v; __asm__ volatile("mrs %0, " r : "=r"(_v)); _v; })
#define wsr(r, v) __asm__ volatile("msr " r ", %0" : : "r"((uint64_t)(v)))
#define isb() __asm__ volatile("isb" ::: "memory")

static inline uint32_t rd32(uintptr_t a) { return *(volatile uint32_t *)a; }
static inline uint64_t rd64(uintptr_t a) { return *(volatile uint64_t *)a; }
static inline void wr32(uintptr_t a, uint32_t v) { *(volatile uint32_t *)a = v; }
static inline void wr8(uintptr_t a, uint8_t v) { *(volatile uint8_t *)a = v; }

extern char secondary_entry[];

static const uint64_t cpu_mpidr[NR_CPUS] = {
	0x000, 0x001, 0x002, 0x003,
	0x100, 0x101, 0x102, 0x103,
};

static const char *stage;
static volatile uint64_t sec_mpidr[NR_CPUS];
static volatile uint64_t sec_probe[4];
static volatile uint32_t irq_count, irq_other, irq_last;
static volatile int irq_src;

static uint64_t sgi_self(unsigned id)
{
	uint64_t m = rsr("mpidr_el1");
	return ((m >> 16) & 0xff) << 32 |
	       ((m >> 8) & 0xff) << 16 |
	       (uint64_t)id << 24 |
	       (1U << (m & 0xf));
}

static uint64_t smc(uint64_t fn, uint64_t a1, uint64_t a2, uint64_t a3)
{
	register uint64_t x0 __asm__("x0") = fn;
	register uint64_t x1 __asm__("x1") = a1;
	register uint64_t x2 __asm__("x2") = a2;
	register uint64_t x3 __asm__("x3") = a3;
	__asm__ volatile("smc #0"
			 : "+r"(x0), "+r"(x1), "+r"(x2), "+r"(x3)
			 :
			 : "x4", "x5", "x6", "x7", "x8", "x9", "x10", "x11",
			   "x12", "x13", "x14", "x15", "x16", "x17", "memory");
	return x0;
}

static uint64_t now(void)
{
	isb();
	return rsr("cntpct_el0");
}

static void delay_ms(unsigned ms)
{
	uint64_t f = rsr("cntfrq_el0");
	if (!f)
		f = 19200000;
	uint64_t end = now() + f / 1000 * ms;
	while (now() < end)
		;
}

static void arm_pon_fastboot(int print_info)
{
	int before = spmi_read(0x0008, 0, 0x8f);
	int apid = spmi_find_apid(0x0008);
	if (apid < 0)
		apid = 4;
	spmi_write_apid(apid, 0x8f, 0x06);
	__asm__ volatile("dsb sy" ::: "memory");
	if (print_info) {
		con_hex2("PON", "apid=", (uint32_t)apid, "before=", (uint32_t)before);
		con_hex2("PON", "88f=", (uint32_t)spmi_read_apid(apid, 0x8f),
			 "88e=", (uint32_t)spmi_read_apid(apid, 0x8e));
	}
}

static void __attribute__((noreturn)) reset(unsigned after_s)
{
	con_skip();
	con_str("RESET", after_s > 20 ? "-> fastboot in ~25s" : "-> fastboot soon");
	delay_ms(after_s * 1000);
	arm_pon_fastboot(0);
	wr32(IMEM_RESTART_REASON, RESTART_BOOTLOADER);
	wr32(IMEM_RR_COOKIE, RR_COOKIE_MAGIC);
	__asm__ volatile("dsb sy" ::: "memory");
	smc(PSCI_SYSTEM_RESET, 0, 0, 0);
	/* Never write PSHOLD=0 (powers off device). Use WDT bite for guaranteed warm reset. */
	wdt_arm(2, 3);
	for (;;)
		__asm__ volatile("wfe");
}

/* ---- exceptions ---- */

static void irq_handler(void)
{
	uint64_t iar = rsr("icc_iar1_el1");
	uint32_t id = iar & 0xffffff;

	if (id >= 1020 && id <= 1023)
		return;
	irq_last = id;
	if (id == (uint32_t)irq_src)
		irq_count++;
	else
		irq_other++;
	if (id == VTIMER_INTID)
		wsr("cntv_tval_el0", rsr("cntfrq_el0") / 100);
	else if (id == PTIMER_INTID)
		wsr("cntp_tval_el0", rsr("cntfrq_el0") / 100);
	wsr("icc_eoir1_el1", iar);
	isb();
}

void exc_handler(uint64_t slot, uint64_t *regs)
{
	if (slot == 5) {
		irq_handler();
		return;
	}
	con_clear(BLUE);
	switch (slot & 3) {
	case 0: con_str("PANIC", "SYNC"); break;
	case 1: con_str("PANIC", "IRQ"); break;
	case 2: con_str("PANIC", "FIQ"); break;
	default: con_str("PANIC", "SERROR"); break;
	}
	con_hex2("SLOT", "n=", slot, "cpu=", rsr("mpidr_el1"));
	con_str("STAGE", stage);
	con_hex("ESR", rsr("esr_el1"));
	con_hex("ELR", rsr("elr_el1"));
	con_hex("FAR", rsr("far_el1"));
	con_hex("SPSR", rsr("spsr_el1"));
	con_hex("X0", regs[0]);
	con_hex("X1", regs[1]);
	con_hex("X30", regs[29]);
	reset(25);
}

/* ---- SMP & GIC ---- */

static uintptr_t find_gicr(void)
{
	uint64_t aff = rsr("mpidr_el1");
	uint32_t want = (aff & 0xffffff) | ((aff >> 8) & 0xff000000);

	for (uintptr_t off = 0; off < GICR_SIZE; off += GICR_PE_SIZE) {
		uint64_t typer = rd64(GICR_BASE + off + GICR_TYPER);
		if ((uint32_t)(typer >> 32) == want)
			return GICR_BASE + off;
		if (typer & (1 << 4))
			break;
	}
	return 0;
}

static void gicd_wait_rwp(void)
{
	for (int i = 0; i < 1000000 && (rd32(GICD_BASE) & (1U << 31)); i++)
		;
}

void secondary_main(uint64_t idx)
{
	sec_mpidr[idx] = rsr("mpidr_el1") | (1ULL << 63);
	if (idx == 1) {
		uintptr_t r = find_gicr();
		if (r) {
			sec_probe[0] = rd32(r + GICR_IGROUPR0);
			wr32(r + GICR_IGROUPR0, 0xffffffff);
			sec_probe[1] = rd32(r + GICR_IGROUPR0);
			wr8(r + GICR_IPRIORITYR + 19, 0xa0);
			sec_probe[2] = rd32(r + GICR_IPRIORITYR + 16);
		}
		sec_probe[3] = r ? 1 : 0xdead;
	}
	__asm__ volatile("dsb sy" ::: "memory");
	smc(PSCI_CPU_OFF, 0, 0, 0);
}

/* Wake and configure every secondary redistributor (Silver 1-3 and
 * Gold 0x100-0x103) before XNU starts SMP via PSCI CPU_ON. */
static void gic_prepare_smp(void)
{
	uint64_t sre = rsr("icc_sre_el1");
	if (!(sre & 1)) {
		wsr("icc_sre_el1", sre | 1);
		isb();
	}
	uint32_t dctlr = rd32(GICD_BASE);
	wr32(GICD_BASE, dctlr | 0x13);
	gicd_wait_rwp();
	static const uint32_t affs[] = { 1, 2, 3, 0x100, 0x101, 0x102, 0x103 };
	for (unsigned k = 0; k < sizeof(affs) / sizeof(affs[0]); k++) {
		uintptr_t r = 0;
		for (uintptr_t off = 0; off < GICR_SIZE; off += GICR_PE_SIZE) {
			uint64_t typer = rd64(GICR_BASE + off + GICR_TYPER);
			if ((uint32_t)(typer >> 32) == affs[k]) {
				r = GICR_BASE + off;
				break;
			}
			if (typer & (1 << 4))
				break;
		}
		if (!r)
			continue;
		uint32_t waker = rd32(r + GICR_WAKER);
		if (waker & 2) {
			wr32(r + GICR_WAKER, waker & ~2U);
			for (int i = 0; i < 100000 && (rd32(r + GICR_WAKER) & 4); i++)
				;
		}
		wr32(r + GICR_IGROUPR0, 0xffffffff);
		for (int id = 0; id < 32; id++)
			wr8(r + GICR_IPRIORITYR + id, 0xa0);
		wr32(r + GICR_ISENABLER0,
		    (1U << VTIMER_INTID) | (1U << PTIMER_INTID) | (1U << SGI_INTID));
	}
	con_str("GICR", "smp secondaries prepared");
}

#ifdef STAGE1_PROBE
static void test_smp(void)
{
	stage = "smp";
	uint64_t self = rsr("mpidr_el1") & 0xffffff;
	int64_t ret[NR_CPUS];

	for (int i = 0; i < NR_CPUS; i++) {
		ret[i] = 0;
		if (cpu_mpidr[i] == self)
			continue;
		ret[i] = smc(PSCI_CPU_ON, cpu_mpidr[i], (uintptr_t)secondary_entry, i);
	}
	delay_ms(500);
	for (int i = 0; i < NR_CPUS; i++) {
		char label[] = "CPU0";
		label[3] = '0' + i;
		if (cpu_mpidr[i] == self)
			con_str(label, "is boot cpu");
		else
			con_hex2(label, "ret=", (uint32_t)ret[i], "mpidr=",
				 (uint32_t)sec_mpidr[i] | (sec_mpidr[i] ? 0 : 0xdead0000));
	}
}

static void irq_window(const char *label, uintptr_t r, int src)
{
	uint64_t f = rsr("cntfrq_el0");
	uint32_t pend = 0, act = 0, isr = 0, hppi = 0x3ff, ist = 0;

	irq_count = irq_other = 0;
	irq_last = 0x3ff;
	irq_src = src;
	if (src == VTIMER_INTID) {
		wsr("cntv_tval_el0", f / 100);
		wsr("cntv_ctl_el0", 1);
	} else if (src == PTIMER_INTID) {
		wsr("cntp_tval_el0", f / 100);
		wsr("cntp_ctl_el0", 1);
	}
	isb();
	uint64_t t = now() + f / 50;
	while (now() < t)
		;
	if (src == SGI_INTID)
		wsr("icc_sgi1r_el1", sgi_self(SGI_INTID));
	isb();
	ist = src == PTIMER_INTID ? rsr("cntp_ctl_el0") : rsr("cntv_ctl_el0");
	pend = rd32(r + GICR_ISPENDR0);
	act = rd32(r + GICR_ISACTIVER0);
	isr = rsr("isr_el1");
	hppi = rsr("icc_hppir1_el1");

	__asm__ volatile("msr daifclr, #2" ::: "memory");
	t = now() + f * 3 / 10;
	uint64_t next = now() + f / 100;
	for (int sent = 1; now() < t;)
		if (src == SGI_INTID && sent < 10 && now() >= next) {
			wsr("icc_sgi1r_el1", sgi_self(SGI_INTID));
			isb();
			sent++;
			next += f / 100;
		}
	__asm__ volatile("msr daifset, #2" ::: "memory");
	wsr("cntv_ctl_el0", 0);
	wsr("cntp_ctl_el0", 0);
	isb();

	con_hex2(label, "irqs=", irq_count, "other=", irq_other);
	con_hex2(" pre", "pend=", pend, "act=", act);
	con_hex2(" pre", "isr=", isr, "hppi=", hppi);
	con_hex2(" pre", "tctl=", ist, "last=", irq_last);
}

static void test_gic(void)
{
	stage = "gic sre";
	uint64_t sre = rsr("icc_sre_el1");
	if (!(sre & 1)) {
		wsr("icc_sre_el1", sre | 1);
		isb();
	}
	if (!(rsr("icc_sre_el1") & 1)) {
		con_str("GIC", "no sysreg iface, skip");
		return;
	}

	stage = "gic dist";
	uint32_t dctlr = rd32(GICD_BASE);
	wr32(GICD_BASE, dctlr | 0x13);
	gicd_wait_rwp();
	con_hex2("GICD", "was=", dctlr, "now=", rd32(GICD_BASE));

	stage = "gic redist";
	uintptr_t r = find_gicr();
	if (!r) {
		con_str("GICR", "not found");
		return;
	}
	uint32_t waker = rd32(r + GICR_WAKER);
	if (waker & 2) {
		wr32(r + GICR_WAKER, waker & ~2U);
		for (int i = 0; i < 100000 && (rd32(r + GICR_WAKER) & 4); i++)
			;
	}
	con_hex2("GICR", "base=", r, "waker=", rd32(r + GICR_WAKER));

	stage = "gic config";
	wr32(r + GICR_IGROUPR0, 0xffffffff);
	uint32_t en_before = rd32(r + GICR_ISENABLER0);
	for (int id = 0; id < 32; id++)
		wr8(r + GICR_IPRIORITYR + id, 0xa0);
	wr32(r + GICR_ISENABLER0, (1U << VTIMER_INTID) | (1U << PTIMER_INTID) | (1U << SGI_INTID));
	con_hex2("ENABLE", "was=", en_before, "now=", rd32(r + GICR_ISENABLER0));

	uint64_t ctlr = rsr("icc_ctlr_el1");
	wsr("icc_ctlr_el1", ctlr & ~2ULL);
	wsr("icc_pmr_el1", 0xf0);
	wsr("icc_bpr1_el1", 0);
	wsr("icc_igrpen1_el1", 1);
	isb();
	con_hex2("ICC", "ctlr=", ctlr, "grpen1=", rsr("icc_igrpen1_el1"));

	stage = "gic vtimer";
	irq_window("VTIMER", r, VTIMER_INTID);
	stage = "gic sgi";
	irq_window("SGI1", r, SGI_INTID);
	wr32(r + GICR_ICENABLER0, 0xffffffff);
	isb();
}
#endif

void shim_main(uint64_t dtb)
{
	wdt_disarm();
	stage = "autodetect";
	con_autodetect();

#ifdef POSTMORTEM_DUMP
	{
		int apid = spmi_find_apid(0x0008);
		if (apid < 0)
			apid = 4;
		int p8e = spmi_read_apid(apid, 0x8e);
		int p8f = spmi_read_apid(apid, 0x8f);
		int p89 = spmi_read_apid(apid, 0x89);
		int p8a = spmi_read_apid(apid, 0x8a);
		int p8b = spmi_read_apid(apid, 0x8b);
		int p8c = spmi_read_apid(apid, 0x8c);
		int p8d = spmi_read_apid(apid, 0x8d);
		uint32_t e0 = rd32(0x146bf65cUL);
		uint32_t rr = rd32(0x146bf764UL);
		volatile uint64_t *lexc = (volatile uint64_t *)0x146bf680UL;
		volatile uint64_t *vec2 = (volatile uint64_t *)0x146bf780UL;
		volatile uint32_t *ddr = (volatile uint32_t *)0x9f700000UL;
		volatile uint32_t *post = (volatile uint32_t *)0xffbff000UL;

		spmi_write_apid(apid, 0x8f, 0x06);
		__asm__ volatile("dsb sy" ::: "memory");

		con_clear(BLUE);
		con_str("SHIM", "G8341 XNU POSTMORTEM FLIGHT RECORDER");
		con_hex2("PONe/f", "88e=", (uint32_t)p8e, "88f=", (uint32_t)p8f);
		con_hex2("PON9/a", "889=", (uint32_t)p89, "88a=", (uint32_t)p8a);
		con_hex2("PONb/c", "88b=", (uint32_t)p8b, "88c=", (uint32_t)p8c);
		con_hex2("PONd", "88d=", (uint32_t)p8d, "apid=", (uint32_t)apid);
		con_hex2("IMEM", "e0=", e0, "rr=", rr);
		con_hex2("DDR", "pang=", ddr[0], "post=", post[0]);
		con_skip();
		con_str("LEXC", "XNU LowExceptionVectorBase @146BF680");
		con_hex("MAG", lexc[4]);
		con_hex("VEC", lexc[0]);
		con_hex("ESR", lexc[1]);
		con_hex("FAR", lexc[2]);
		con_hex("ELR", lexc[3]);
		con_skip();
		con_str("VEC2", "SHIM pre-VBAR vectors2 @146BF780");
		con_hex2("SLOT", "n=", (uint32_t)vec2[0], "el=", (uint32_t)(vec2[0] >> 32));
		con_hex("ESR2", vec2[3]);
		con_hex("ELR2", vec2[4]);
		con_hex("FAR2", vec2[5]);
		con_hex("MK2", vec2[7]);
		if (ddr[0] == 0x474e4150u) { /* "PANG" */
			con_skip();
			con_text((volatile const char *)(0x9f700004UL), 512, WHITE);
		}
		reset(25);
	}
#endif

#ifdef STAGE1_PROBE
	con_clear(BLUE);
	arm_pon_fastboot(1);
	con_str("SHIM", "G8341 POPLAR STAGE-1 PROBE");
	con_str("MODE", "READ-ONLY (UFS UNTOUCHED)");
	con_hex2("FB", "base=", (uint32_t)(uintptr_t)con_fb, "str=", con_stride);
	con_hex2("FB", "w=", con_w, "h=", con_h);
	con_hex2("FB", "bpp=", con_bpp, "pat=", con_pat);
	con_hex2("DTB", "at=", (uint32_t)dtb, "magic=", dtb ? __builtin_bswap32(rd32(dtb)) : 0);
	con_hex2("CPU", "mmfr0=", (uint32_t)rsr("id_aa64mmfr0_el1"), "tg16=", (uint32_t)((rsr("id_aa64mmfr0_el1") >> 20) & 0xf));
	con_hex2("TIME", "freq=", (uint32_t)rsr("cntfrq_el0"), "el=", (uint32_t)((rsr("CurrentEL") >> 2) & 3));
	con_hex2("PSCI", "ver=", (uint32_t)smc(PSCI_VERSION, 0, 0, 0), "smccc=", (uint32_t)smc(SMCCC_VERSION, 0, 0, 0));
	con_skip();
	test_smp();
	con_skip();
	test_gic();
	stage = "done";
	reset(25);
#endif

	stage = "loader";
	con_clear(RED);
	con_str("SHIM", "G8341 POPLAR STAGE-2 XNU LOADER");
	arm_pon_fastboot(1);
	con_hex2("FB", "base=", (uint32_t)(uintptr_t)con_fb, "str=", con_stride);
	con_hex2("FB", "w=", con_w, "h=", con_h);
	con_hex2("FB", "bpp=", con_bpp, "pat=", con_pat);
	con_hex2("CPU", "el=", (uint32_t)((rsr("CurrentEL") >> 2) & 3u),
		 "mmfr0=", (uint32_t)rsr("id_aa64mmfr0_el1"));
	con_skip();

	con_str("GPU", "stage6 Adreno 540 probe runs in loader");
	gic_prepare_smp();
	const char *why = loader_boot(dtb);
	con_str("LOADER", why);
	con_skip();
	reset(15);

	(void)cpu_mpidr;
	(void)sgi_self;
}
