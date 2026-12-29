/*
 * Built-in IOMobileFramebuffer for SWEET: the ABL's continuous-splash
 * framebuffer (1080x2400 a8r8g8b8 in RAM, the panel scans it out by
 * itself) as the main display, driven by CoreAnimation's CPU renderer.
 *
 * IOMobileFramebuffer.framework (iOS 16.7) counts /arm-io children with
 * device_type "display-subsystem", waits for that many services matching
 * IOServiceMatching("IOMobileFramebuffer"), opens each with type 0 and
 * reads canvas-width/canvas-height from the service's provider. The class
 * here (AppleCLCD, an IOMobileFramebuffer) matches the /arm-io/disp0 nub.
 *
 * User client selectors used by CoreAnimation:
 *   3  GetLayerDefaultSurface [layer, ?] -> [IOSurface port name]
 *   4  SwapBegin -> [swap id]
 *   5  SwapEnd, struct 0x46c: +0x50 swap id, +0x54 IOSurface id per layer
 *      (4 layers), +0x64 rect a / +0xc4 rect b per layer (int x,y,w,h),
 *      +0x104 enabled layer mask
 *   6  SwapWait, 7 GetID, 8 GetDisplaySize -> [w, h],
 *   12 RequestPowerChange [state]: 0 = display off (backboardd, power
 *      button / auto-lock), else on. Off fades the panel out over a few
 *      vsyncs (halving each pixel) and keeps it black until on again;
 *      the panel itself stays powered (AMOLED black pixels are off).
 *   18 IsMainDisplay,
 *   28 GetDotPitch, 72 Enable/DisableNotifications [func, refcon, type, 0]
 * Everything else is accepted and logged once.
 *
 * SwapEnd copies the enabled layers' surfaces into the panel memory (no
 * scaling, CPU copy). Vsync (notification type 5) is a 60 Hz timer that
 * sends (count, mach_absolute_time, 0) as 32-bit halves to clients that
 * enabled it, through the port they registered (IOConnectSetNotificationPort).
 *
 * The panel memory itself is published as an IOSurface and returned as the
 * default framebuffer surface. The kernel text console keeps drawing over
 * the GUI by default: boot-arg sweetfb_noconsole=1 stops drawing it from
 * the first swap on (it still reaches the persistent log; panics draw).
 */
#include "SweetSurface.h"
#include "M30CPURenderCore.h"
#include <kern/thread_call.h>

/* M30 v87: cumulative submission-path counters, reported periodically. */
static struct {
	uint64_t calls, reports, seq, sel[128], swaps;
	int64_t in17, out17, in27, out27;
	uint64_t cb_entry, cb_locked, arm_attempt, arm_fail;
	uint64_t arm_done, arm_post, cb_tail, cb_off;
	uint64_t lock_waits, lock_ticks, lock_max;
	uint64_t vsync_arm, vsync_fire, flush_true;
	uint64_t dirty_set, dirty_clear;
	uint64_t lock_try_fail, dirty_seen, rec_small;
} sweet_trace;
static uint64_t m30_fb_vsync_ptr; /* set inside AppleCLCD, avoids protected access */

/*
 * M30 v94b: independent periodic watchdog.
 *
 * It is a raw thread_call in THREAD_CALL_PRIORITY_HIGH, i.e. its own group
 * lock and its own delayed_timers[] entry, not the KernelHigh group used by
 * fVsync and not the fVsync workloop.  It does not depend on externalMethod
 * being called.  It prints a bounded number of compact lines and then stops
 * printing (the call itself stops after SWEET_WD_MAX_TICKS).
 */
#define SWEET_WD_INTERVAL_NS 1000000000ULL
#define SWEET_WD_MAX_TICKS   1200
#define SWEET_WD_MAX_CHANGES 40
static thread_call_t sweet_wd_call;
static uint64_t sweet_wd_ticks;
static uint64_t sweet_wd_changes;
static uint64_t sweet_wd_last_time;
static uint64_t sweet_wd_last_tick;
static void sweet_wd_start(void);

/*
 * M30 v93: counters published by the IOTimerEventSource / thread_call
 * diagnostics (patches 0452/0453). They are plain cumulative 64-bit
 * globals; this file only reads them when it prints its bounded trace, so
 * no logging or extra work happens in the timer or callout hot paths.
 * Weak references keep this patch linkable on its own.
 */
extern "C" {
extern uint64_t m30_tes_self[8] __attribute__((weak));
extern uint64_t m30_tes_ctr[8][9] __attribute__((weak));
extern int64_t  m30_tes_last_count[8] __attribute__((weak));
extern int64_t  m30_tes_last_gen[8] __attribute__((weak));
extern uint64_t m30_tes_wake[8] __attribute__((weak));
extern uint64_t m30_tes_wake_race[8] __attribute__((weak));
extern uint64_t m30_tc_snap[] __attribute__((weak));
extern uint64_t m30_tc_snap_state[8] __attribute__((weak));
extern uint64_t m30_tc_snap_stage[2] __attribute__((weak));
extern uint64_t m30_tc_snap_extra[5] __attribute__((weak));
extern void m30_tc_snapshot(void) __attribute__((weak));
extern int m30_tc_snapshot_try(void) __attribute__((weak));
extern uint64_t m30_at_cpu[8][14] __attribute__((weak));
extern uint64_t m30_at_last[8] __attribute__((weak));
extern uint64_t m30_at_stage[8][5] __attribute__((weak));
extern int m30_at_snapshot_stage(unsigned int cpu, uint64_t *out) __attribute__((weak));
}


extern "C" int sweet_console_muted;     /* osfmk/console/serial_console.c */

#if defined(ARM64_BOARD_CONFIG_SWEET) || defined(ARM64_BOARD_CONFIG_A5XELTE)
#include <IOKit/IOService.h>
#include <IOKit/IOUserClient.h>
#include <IOKit/IOKitKeys.h>
#include <IOKit/IOLib.h>
#include <IOKit/IOLocks.h>
#include <IOKit/IOWorkLoop.h>
#include <IOKit/IOTimerEventSource.h>
#include <IOKit/system.h>
#include <libkern/c++/OSData.h>
#include <pexpert/pexpert.h>
#include <pexpert/arm64/board_config.h>
#include <kern/clock.h>
#include <sys/proc.h>

enum {
	kSweetFBGetLayerDefaultSurface  = 3,
	kSweetFBSwapBegin               = 4,
	kSweetFBSwapEnd                 = 5,
	kSweetFBSwapWait                = 6,
	kSweetFBGetID                   = 7,
	kSweetFBGetDisplaySize          = 8,
	kSweetFBRequestPowerChange      = 12,
	kSweetFBIsMainDisplay           = 18,
	kSweetFBGetDotPitch             = 28,
	kSweetFBNotifications           = 72,
};

#define SWEET_FB_SWAP_REC_SIZE          0x46c
#define SWEET_FB_LAYERS                 4
#define SWEET_FB_NOTIFY_TYPES           16
#define SWEET_FB_NOTIFY_VSYNC           5
#define SWEET_FB_VSYNC_US               16667
#if defined(ARM64_BOARD_CONFIG_M30LTE)
#define SWEET_FB_DOT_PITCH              M30LTE_FB_DOT_PITCH
#elif defined(ARM64_BOARD_CONFIG_A5XELTE)
#define SWEET_FB_DOT_PITCH              424     /* 1080 pixels across 5.2 inches */
#else
#define SWEET_FB_DOT_PITCH              458     /* ppi, as the iPhone X panel */
#endif
/*
 * The iOS userland only has status bar / layout data for real iPhone
 * screens (UIKit: "No status bar visual provider for screen", the red
 * rdar://45025538 bar for 360x800 points). The display is therefore
 * presented as the iPhone X panel, 1125x2436 (375x812 points @3x), and the
 * centered 1080x2400 part of it is shown on the 1080x2400 panel.
 * Boot-arg sweetfb_native=1 presents the real panel size instead.
 */
#define SWEET_FB_LOGICAL_W              1125
#define SWEET_FB_LOGICAL_H              2436
#define SWEET_FB_FORMAT_BGRA            0x42475241

class IOMobileFramebuffer : public IOService {
	OSDeclareDefaultStructors(IOMobileFramebuffer);
};

OSDefineMetaClassAndStructors(IOMobileFramebuffer, IOService);

class IOMobileFramebufferUserClient;

class AppleCLCD : public IOMobileFramebuffer {
	OSDeclareDefaultStructors(AppleCLCD);

	IOWorkLoop         *fWorkLoop;
	IOTimerEventSource *fVsync;
	uint64_t            fVsyncCount;

	static void vsyncFired(OSObject *owner, IOTimerEventSource *sender);

public:
	uint64_t      fPhys;
	uint32_t      fWidth, fHeight, fRowBytes;
	uint32_t      fLogicalW, fLogicalH;     /* size reported to userland */
	int32_t       fOffX, fOffY;             /* logical origin of the panel */
	uintptr_t     fPixels;          /* kernel mapping of the panel memory */
	IOMemoryMap  *fMap;
	SweetSurface *fSurface;         /* the panel memory as an IOSurface */
	IOLock       *fLock;            /* swaps and client list */
	OSArray      *fClients;
	uint32_t      fSwapID;
	bool          fConsolePaused;
	uint8_t       fPending[SWEET_FB_SWAP_REC_SIZE];     /* latest swap, not yet shown */
	bool          fDirty;
	uint32_t      fFlushTicks;    /* vsync ticks between panel copies */
#if defined(ARM64_BOARD_CONFIG_A5XELTE)
	bool          fPerfLog;       /* A5-only copy timing; never on the donor */
	uint64_t      fPerfFrames;
	uint64_t      fPerfBytes;
	uint64_t      fPerfNS;
	uint64_t      fPerfMaxNS;
	uint64_t      fPerfWindowStart;
#endif
	bool          fPowerOff;      /* RequestPowerChange(0) */
	uint32_t      fFadeStep;      /* fade-out steps done while off */
	uint32_t      fColorID;       /* selector 64 +4 / selector 23 arg1 (20H392 proven) */
	uint32_t      fTimingID;      /* selector 64 +8 / selector 23 arg2 (20H392 proven) */

	bool start(IOService *provider) APPLE_KEXT_OVERRIDE;
	void addClient(IOMobileFramebufferUserClient *client);
	void removeClient(IOMobileFramebufferUserClient *client);
	void swap(const uint8_t *rec);
	uint64_t present(const uint8_t *rec);
	uint64_t presentEngine(const uint8_t *rec);
};

OSDefineMetaClassAndStructors(AppleCLCD, IOMobileFramebuffer);

class IOMobileFramebufferUserClient : public IOUserClient {
	OSDeclareDefaultStructors(IOMobileFramebufferUserClient);

public:
	AppleCLCD          *fFB;
	task_t              fTask;
	mach_port_t         fPort;
	io_user_reference_t fFunc[SWEET_FB_NOTIFY_TYPES];
	io_user_reference_t fRefcon[SWEET_FB_NOTIFY_TYPES];

	bool initWithTask(task_t owningTask, void *securityID, UInt32 type) APPLE_KEXT_OVERRIDE;
	bool start(IOService *provider) APPLE_KEXT_OVERRIDE;
	IOReturn clientClose(void) APPLE_KEXT_OVERRIDE;
	IOReturn registerNotificationPort(mach_port_t port, UInt32 type,
	    io_user_reference_t refCon) APPLE_KEXT_OVERRIDE;
	IOReturn externalMethod(uint32_t selector, IOExternalMethodArguments *args,
	    IOExternalMethodDispatch *dispatch, OSObject *target,
	    void *reference) APPLE_KEXT_OVERRIDE;
	void notify(uint32_t type, const uint64_t *values, uint32_t count);
};

OSDefineMetaClassAndStructors(IOMobileFramebufferUserClient, IOUserClient);

static bool sweet_fb_mute_console;
static volatile uint32_t sweet_fb_present_stage;
static volatile uint32_t sweet_pe_enter;
static volatile uint32_t sweet_pe_done;
static volatile uint32_t sweet_pe_last_copied;
static volatile uint32_t sweet_pe_null;
static volatile uint32_t sweet_swap_do_present;
static volatile uint32_t sweet_swap_present_ret;
static volatile uint32_t sweet_pe_last_id;
static volatile uint32_t sweet_fb_sel_log[16];
static volatile uint32_t sweet_fb_sel_log_count;
static volatile uint32_t sweet_fb_sel_swapbegin;
static volatile uint32_t sweet_fb_sel_swapend;
static volatile uint32_t sweet_fb_sel_setmode23;
static volatile uint32_t sweet_fb_sel_getmode64;
extern volatile uint32_t sweet_cnputs_stage;
extern volatile uint32_t sweet_cnputs_count;
extern "C" void m30_pmsg_emit(const uint8_t *msg, uint32_t len);

static inline void
m30_pe_u32(char *buf, int *n, int max, uint32_t v)
{
	char tmp[10];
	int i = 0;
	if (v == 0) { if (*n < max) buf[(*n)++] = '0'; return; }
	while (v && i < 10) { tmp[i++] = (char)('0' + (v % 10)); v /= 10; }
	while (i-- && *n < max) buf[(*n)++] = tmp[i];
}

static void
m30_pe_emit(const char *tag, uint32_t a, uint32_t b, uint32_t c, uint32_t d)
{
	char buf[96];
	int n = 0;
	const int max = (int)sizeof(buf) - 1;
	while (*tag && n < 40) buf[n++] = *tag++;
	if (n + 3 < max) { buf[n++]=' '; buf[n++]='a'; buf[n++]='='; m30_pe_u32(buf,&n,max,a); }
	if (n + 3 < max) { buf[n++]=' '; buf[n++]='b'; buf[n++]='='; m30_pe_u32(buf,&n,max,b); }
	if (n + 3 < max) { buf[n++]=' '; buf[n++]='c'; buf[n++]='='; m30_pe_u32(buf,&n,max,c); }
	if (n + 3 < max) { buf[n++]=' '; buf[n++]='d'; buf[n++]='='; m30_pe_u32(buf,&n,max,d); }
	m30_pmsg_emit((const uint8_t*)buf, (uint32_t)n);
}


bool
AppleCLCD::start(IOService *provider)
{
	PE_Video video;

	if (!IOService::start(provider)) {
		return false;
	}
	PE_current_console(&video);
#if defined(ARM64_BOARD_CONFIG_M30LTE)
	/* The M30 S-Boot/DECON handoff scans out this physical XRGB8888 buffer. */
	fPhys = M30LTE_FB_PA;
	fWidth = M30LTE_FB_WIDTH;
	fHeight = M30LTE_FB_HEIGHT;
	fRowBytes = M30LTE_FB_STRIDE;
#elif defined(ARM64_BOARD_CONFIG_A5XELTE)
	/* The donor loader's DECON handoff scans out this physical XRGB8888 buffer.
	 * It does not fill boot_args.Video, so PE_current_console is empty.
	 * Keep the physical address out of the generic path. */
	fPhys = 0x67000000ULL;
	fWidth = 1080;
	fHeight = 1920;
	fRowBytes = 4320;
#else
	fPhys = video.v_baseAddr;
	fWidth = (uint32_t)video.v_width;
	fHeight = (uint32_t)video.v_height;
	fRowBytes = (uint32_t)video.v_rowBytes;
#endif
	if (fPhys == 0 || fWidth == 0 || fHeight == 0 || fRowBytes < fWidth * 4) {
		IOLog("SWEET FB: no boot framebuffer\n");
		return false;
	}
	int native = 0;
	PE_parse_boot_argn("sweetfb_native", &native, sizeof(native));
	fLogicalW = fWidth;
	fLogicalH = fHeight;
#if !defined(ARM64_BOARD_CONFIG_A5XELTE)
	if (!native && fWidth <= SWEET_FB_LOGICAL_W && fHeight <= SWEET_FB_LOGICAL_H) {
		fLogicalW = SWEET_FB_LOGICAL_W;
		fLogicalH = SWEET_FB_LOGICAL_H;
	}
#endif
	fOffX = (int32_t)(fLogicalW - fWidth) / 2;
	fOffY = (int32_t)(fLogicalH - fHeight) / 2;
	fLock = IOLockAlloc();
	fClients = OSArray::withCapacity(4);
	fSurface = sweet_surface_create_physical(fPhys, fWidth, fHeight, fRowBytes, SWEET_FB_FORMAT_BGRA);
	fPixels = fSurface != NULL ? fSurface->kernelAddress() : 0;
	fWorkLoop = IOWorkLoop::workLoop();
	if (fLock == NULL || fClients == NULL || fPixels == 0 || fWorkLoop == NULL) {
		IOLog("SWEET FB: setup failed\n");
		OSSafeReleaseNULL(fSurface);    /* stays published: also held by the table */
		OSSafeReleaseNULL(fWorkLoop);
		return false;
	}

	{
		int testpat = 0;
		PE_parse_boot_argn("sweetfb_testpattern", &testpat, sizeof(testpat));
		if (testpat) {
			uint64_t patBytes = (uint64_t)fRowBytes * fHeight;
			IOLog("SWEET FB: testpattern start phys=0x%llx virt=%p %ux%u stride=%u bytes=%llu map=ok\n",
			    fPhys, (void *)fPixels, fWidth, fHeight, fRowBytes, patBytes);
			/* Deterministic 8 vertical RGB bars, BGRA/XRGB8888 32bpp. */
			for (uint32_t y = 0; y < fHeight; y++) {
				volatile uint32_t *row = (volatile uint32_t *)(fPixels + (uint64_t)y * fRowBytes);
				for (uint32_t x = 0; x < fWidth; x++) {
					uint32_t bar = (x * 8) / fWidth;
					uint32_t pix;
					switch (bar) {
					case 0: pix = 0xFFFFFFFF; break; /* white */
					case 1: pix = 0xFF00FFFF; break; /* cyan (G+B) */
					case 2: pix = 0xFFFFFF00; break; /* yellow (R+G) */
					case 3: pix = 0xFF00FF00; break; /* green */
					case 4: pix = 0xFFFF00FF; break; /* magenta */
					case 5: pix = 0xFF0000FF; break; /* red */
					case 6: pix = 0xFFFF0000; break; /* blue */
					default: pix = 0xFF000000; break; /* black */
					}
					row[x] = pix;
				}
			}
			/* Barrier for WC mapping (verified pattern: xnu/osfmk/arm64/sweet_early.c). */
			__asm__ volatile("dsb sy" ::: "memory");
			IOReturn flushRet = kIOReturnUnsupported;
			if (fSurface != NULL && fSurface->memory != NULL) {
				/* Verified IOKit mechanism: incoherent I/O flush for descriptor range. */
				flushRet = fSurface->memory->performOperation(kIOMemoryIncoherentIOFlush, 0, fSurface->allocSize);
			}
			__asm__ volatile("dsb sy" ::: "memory");
			volatile uint32_t *row0 = (volatile uint32_t *)fPixels;
			volatile uint32_t *rowN = (volatile uint32_t *)(fPixels + (uint64_t)(fHeight - 1) * fRowBytes);
			IOLog("SWEET FB: testpattern done flush=0x%x rb0=0x%x rb_mid=0x%x rbN=0x%x last=0x%x\n",
			    flushRet, row0[0], row0[fWidth / 2], rowN[0], rowN[fWidth - 1]);
		}
	}
	fVsync = IOTimerEventSource::timerEventSource(this, &AppleCLCD::vsyncFired);
	if (fVsync == NULL || fWorkLoop->addEventSource(fVsync) != kIOReturnSuccess) {
		IOLog("SWEET FB: no vsync timer\n");
		return false;
	}
	uint32_t hz = 10;
#if defined(ARM64_BOARD_CONFIG_A5XELTE)
	/* A5's 1080x1920 panel copies 8.29 MB per full frame. Keep the
	 * donor's 10 Hz default while allowing 30 Hz on this board. */
	hz = 30;
#endif
	PE_parse_boot_argn("sweetfb_hz", &hz, sizeof(hz));
	{
		int quiet = 0;
#if defined(ARM64_BOARD_CONFIG_A5XELTE)
		if (PE_parse_boot_argn("a5fb_noconsole", &quiet, sizeof(quiet)) && quiet != 0)
#else
		if (PE_parse_boot_argn("sweetfb_noconsole", &quiet, sizeof(quiet)) && quiet != 0)
#endif
			sweet_fb_mute_console = true;
	}
#if defined(ARM64_BOARD_CONFIG_A5XELTE)
	PE_parse_boot_argn("a5fb_hz", &hz, sizeof(hz));
	int perf = 1;
	PE_parse_boot_argn("a5fb_perf", &perf, sizeof(perf));
	fPerfLog = perf != 0;
	fPerfFrames = fPerfBytes = fPerfNS = fPerfMaxNS = 0;
	fPerfWindowStart = mach_absolute_time();
#endif
#if defined(ARM64_BOARD_CONFIG_A5XELTE)
	if (hz == 0) {
		hz = 30;
	} else if (hz > 60) {
		hz = 60;
	}
	/* Round the tick interval up so 31-59 Hz never silently means 60 Hz. */
	fFlushTicks = (60 + hz - 1) / hz;
#else
	fFlushTicks = (hz == 0 || hz >= 60) ? 1 : 60 / hz;
#endif
	fVsync->setTimeoutUS(SWEET_FB_VSYNC_US);
	sweet_wd_start();

	fColorID = 1;
	fTimingID = 1;
	/* IOMobileFramebuffer.framework reads canvas-width/canvas-height
	 * from the service's provider when matching displays. IOMobileFramebufferOpen
	 * reads them via getEDTProperty() as CFData (CFDataGetBytes, up to 4 bytes)
	 * and stores the raw bytes as a native 32-bit value (ARM64 LE). */
	if (provider) {
		uint32_t cw = fLogicalW;
		uint32_t ch = fLogicalH;
		OSData *cwData = OSData::withBytes(&cw, sizeof(cw));
		OSData *chData = OSData::withBytes(&ch, sizeof(ch));
		if (cwData) {
			provider->setProperty("canvas-width", cwData);
			cwData->release();
		}
		if (chData) {
			provider->setProperty("canvas-height", chData);
			chData->release();
		}
	}
	setProperty(kIOUserClientClassKey, "IOMobileFramebufferUserClient");
	setProperty("external", false);
	/* Selector 24 (GetSupportedDigitalOutModes) reads these IORegistry
	 * properties via IORegistryEntryCreateCFProperties on this service.
	 * QuartzCore update_digital_modes (20H392) requires per timing element:
	 * HorizontalAttributes/VerticalAttributes subdicts (Active = pixels),
	 * Score==1 (with IsVirtual==false) and a sync rate; per color element:
	 * ID/PixelEncoding/Depth. IDs here must match selector 64 (+4/+8). */
	{
		OSDictionary *hAttr = OSDictionary::withCapacity(2);
		OSDictionary *vAttr = OSDictionary::withCapacity(3);
		OSDictionary *timing = OSDictionary::withCapacity(5);
		OSDictionary *color = OSDictionary::withCapacity(3);
		OSArray *timings = OSArray::withCapacity(1);
		OSArray *colors = OSArray::withCapacity(1);
		if (hAttr && vAttr && timing && color && timings && colors) {
			hAttr->setObject("Active", OSNumber::withNumber(fLogicalW, 32));
			hAttr->setObject("PixelRepetition", OSNumber::withNumber(0ULL, 32));
			vAttr->setObject("Active", OSNumber::withNumber(fLogicalH, 32));
			vAttr->setObject("PixelRepetition", OSNumber::withNumber(0ULL, 32));
			/* 60 Hz in 16.16 fixed point, as PreciseSyncRate is consumed */
			vAttr->setObject("PreciseSyncRate", OSNumber::withNumber(60ULL << 16, 32));
			vAttr->setObject("SyncRate", OSNumber::withNumber(60ULL, 32));
			timing->setObject("ID", OSNumber::withNumber(fTimingID, 32));
			timing->setObject("Score", OSNumber::withNumber(1ULL, 32));
			timing->setObject("IsVirtual", kOSBooleanFalse);
			timing->setObject("HorizontalAttributes", hAttr);
			timing->setObject("VerticalAttributes", vAttr);
			color->setObject("ID", OSNumber::withNumber(fColorID, 32));
			color->setObject("PixelEncoding", OSNumber::withNumber(0ULL, 32));
			color->setObject("Depth", OSNumber::withNumber(0ULL, 32));
			timing->setObject("ColorModes", colors);
			timings->setObject(timing);
			colors->setObject(color);
			{
				OSDictionary *dispAttr = OSDictionary::withCapacity(2);
				if (dispAttr) {
					dispAttr->setObject("NativeFormatHorizontalPixels", OSNumber::withNumber(fLogicalW, 32));
					dispAttr->setObject("NativeFormatVerticalPixels", OSNumber::withNumber(fLogicalH, 32));
					dispAttr->setObject("Transport", OSString::withCString("MIPI"));
					dispAttr->setObject("BuiltIn", kOSBooleanTrue);
					setProperty("DisplayAttributes", dispAttr);
					OSSafeReleaseNULL(dispAttr);
				}
			}
			setProperty("TimingElements", timings);
			setProperty("ColorElements", colors);
		}
		OSSafeReleaseNULL(hAttr);
		OSSafeReleaseNULL(vAttr);
		OSSafeReleaseNULL(timing);
		OSSafeReleaseNULL(color);
		OSSafeReleaseNULL(timings);
		OSSafeReleaseNULL(colors);
	}
	setProperty("DisplayPipePlaneBaseAlignment", 64ULL, 32);
	registerService();
	IOLog("SWEET FB: AppleCLCD %ux%u stride %u at 0x%llx, default surface %u, presented as %ux%u\n",
	    fWidth, fHeight, fRowBytes, fPhys, fSurface->id, fLogicalW, fLogicalH);
#if defined(ARM64_BOARD_CONFIG_A5XELTE)
	IOLog("A5XELTE FB: requested %u Hz, effective %u Hz, copy timing %s\n",
	    hz, 60 / fFlushTicks, fPerfLog ? "on" : "off");
#endif
	return true;
}

void
AppleCLCD::vsyncFired(OSObject *owner, IOTimerEventSource *sender)
{
	AppleCLCD *fb = (AppleCLCD *)owner;
	/* M30 v95 (Workstream A): re-arm FIRST, before any lock/notify/copy,
	 * and only here.  A hang later in this callback then shows as a stall
	 * (timer keeps firing, fVsyncCount advances) instead of a dead timer. */
	sweet_trace.arm_attempt++;
	if (sender->setTimeoutUS(SWEET_FB_VSYNC_US) != kIOReturnSuccess) {
		sweet_trace.arm_fail++;
	}
	sweet_trace.arm_done++;
	sweet_trace.vsync_arm++;
	uint64_t now = mach_absolute_time();

	sweet_trace.cb_entry++;
	m30_fb_vsync_ptr = (uint64_t)(uintptr_t)fb->fVsync;
	uint64_t count = ++fb->fVsyncCount;
	uint64_t values[6] = {
		(uint32_t)count, (uint32_t)(count >> 32),
		(uint32_t)now, (uint32_t)(now >> 32),
		0, 0,
	};

	uint64_t lw0 = mach_absolute_time();
	/* Trylock probe: distinguish lock-held-by-other from blocked-in-ISR. */
	if (!IOLockTryLock(fb->fLock)) {
		sweet_trace.lock_try_fail++;
		IOLockLock(fb->fLock);
	}
	uint64_t lwd = mach_absolute_time() - lw0;
	sweet_trace.cb_locked++;
	sweet_trace.lock_waits++;
	sweet_trace.lock_ticks += lwd;
	if (lwd > sweet_trace.lock_max) {
		sweet_trace.lock_max = lwd;
	}
	for (unsigned int i = 0; i < fb->fClients->getCount(); i++) {
		IOMobileFramebufferUserClient *client =
		    (IOMobileFramebufferUserClient *)fb->fClients->getObject(i);
		client->notify(SWEET_FB_NOTIFY_VSYNC, values, 6);
	}
	if (fb->fPowerOff) {
		/* Fade out: halve every channel each vsync, then black, then idle. */
		uint32_t step = fb->fFadeStep;
		if (step <= 6) {
			fb->fFadeStep = step + 1;
		}
		IOLockUnlock(fb->fLock);
		if (step <= 6) {
			for (uint32_t y = 0; y < fb->fHeight; y++) {
				volatile uint32_t *row = (volatile uint32_t *)(fb->fPixels + (uint64_t)y * fb->fRowBytes);
				for (uint32_t x = 0; x < fb->fWidth; x++) {
					row[x] = step < 6 ? (row[x] >> 1) & 0x7f7f7f7f : 0;
				}
			}
		}
		sweet_trace.cb_off++;
		return;
	}
	sweet_trace.vsync_fire++;
	bool flush = fb->fDirty && (count % fb->fFlushTicks) == 0;
	if (flush) {
		sweet_trace.flush_true++;
	}
	/* Workstream C diagnostic (bounded): first 8 dirty sightings, then
	 * every 600th vsync.  Count clients that armed vsync notify (sel 72
	 * type 5) AND have a valid notification port. */
	if (fb->fDirty && (sweet_trace.dirty_seen < 8 || (count % 600) == 0)) {
		uint64_t readyF = 0, readyP = 0;
		for (unsigned int i = 0; i < fb->fClients->getCount(); i++) {
			IOMobileFramebufferUserClient *c =
			    (IOMobileFramebufferUserClient *)fb->fClients->getObject(i);
			if (c->fFunc[SWEET_FB_NOTIFY_VSYNC] != 0) {
				readyF++;
			}
			if (c->fPort != MACH_PORT_NULL) {
				readyP++;
			}
		}
		sweet_trace.dirty_seen++;
		IOLog("SWEET FB: vsync count %llu dirty %d powerOff %d flushTicks %u flush %d clients %u readyF %llu readyP %llu\n",
		    count, fb->fDirty, fb->fPowerOff, fb->fFlushTicks, flush,
		    (unsigned int)fb->fClients->getCount(), readyF, readyP);
	}
	/* Workstream A: no allocation under fLock.  Copy into a preallocated
	 * static record under the lock; present() runs after unlock.  The
	 * vsync callback is serialized on the workloop, so one buffer is
	 * enough; a size guard keeps a future size change observable. */
	static uint8_t sweet_flush_rec[SWEET_FB_SWAP_REC_SIZE];
	uint8_t *rec = NULL;
	if (flush) {
		if (sizeof(sweet_flush_rec) >= SWEET_FB_SWAP_REC_SIZE) {
			memcpy(sweet_flush_rec, fb->fPending, SWEET_FB_SWAP_REC_SIZE);
			fb->fDirty = false;
			sweet_trace.dirty_clear++;
			rec = sweet_flush_rec;
		} else {
			sweet_trace.rec_small++;
		}
	}
	IOLockUnlock(fb->fLock);
	if (rec != NULL) {
#if defined(ARM64_BOARD_CONFIG_A5XELTE)
		uint64_t before = fb->fPerfLog ? mach_absolute_time() : 0;
#endif
		uint64_t bytes = fb->present(rec);
#if defined(ARM64_BOARD_CONFIG_A5XELTE)
		if (fb->fPerfLog) {
			uint64_t ns = 0;
			absolutetime_to_nanoseconds(mach_absolute_time() - before, &ns);
			fb->fPerfFrames++;
			fb->fPerfBytes += bytes;
			fb->fPerfNS += ns;
			if (ns > fb->fPerfMaxNS) {
				fb->fPerfMaxNS = ns;
			}
		}
#else
		(void)bytes;
#endif
	}
#if defined(ARM64_BOARD_CONFIG_A5XELTE)
	/* Aggregate after 300 callbacks; measure wall time because expensive
	 * copies can delay the timer and reduce the actual frame rate. */
	if (fb->fPerfLog && (count % 300) == 0) {
		uint64_t elapsedNS = 0;
		uint64_t finished = mach_absolute_time();
		absolutetime_to_nanoseconds(finished - fb->fPerfWindowStart, &elapsedNS);
		if (fb->fPerfFrames != 0 && elapsedNS != 0) {
			uint64_t fpsTenths = fb->fPerfFrames * 10000000000ULL / elapsedNS;
			IOLog("A5XELTE FB: frames=%llu elapsed_ms=%llu fps=%llu.%llu bytes=%llu avg_copy_us=%llu max_copy_us=%llu\n",
			    fb->fPerfFrames, elapsedNS / 1000000, fpsTenths / 10,
			    fpsTenths % 10, fb->fPerfBytes,
			    fb->fPerfNS / fb->fPerfFrames / 1000, fb->fPerfMaxNS / 1000);
		}
		fb->fPerfFrames = fb->fPerfBytes = fb->fPerfNS = fb->fPerfMaxNS = 0;
		fb->fPerfWindowStart = finished;
	}
#endif
	sweet_trace.cb_tail++;
	sweet_trace.arm_post++;
}

void
AppleCLCD::addClient(IOMobileFramebufferUserClient *client)
{
	IOLockLock(fLock);
	fClients->setObject(client);
	IOLockUnlock(fLock);
}

void
AppleCLCD::removeClient(IOMobileFramebufferUserClient *client)
{
	IOLockLock(fLock);
	unsigned int i = fClients->getNextIndexOfObject(client, 0);
	if (i != (unsigned int)-1) {
		fClients->removeObject(i);
	}
	IOLockUnlock(fLock);
}

static uint32_t
get32(const uint8_t *p, uint32_t off)
{
	uint32_t v;
	memcpy(&v, p + off, 4);
	return v;
}

static uint32_t sweet_fb_present_logged;
static m30c_stats_t sweet_fb_stats;
static uint64_t sweet_fb_swap_count;

static void
sweet_wd_action(thread_call_param_t p0 __unused, thread_call_param_t p1 __unused)
{
	uint64_t now = mach_absolute_time();

	if (m30_tc_snapshot_try != NULL) {
		(void)m30_tc_snapshot_try();
	}
	uint64_t ac = (m30_at_last != NULL && m30_at_last[0] < 8) ?
	    m30_at_last[0] : 0;
	uint64_t armq = m30_tc_snap_state != NULL ? m30_tc_snap_state[0] : 0;
	uint64_t soft = m30_tc_snap_state != NULL ? m30_tc_snap_state[1] : 0;
	uint64_t hard = m30_tc_snap_state != NULL ? m30_tc_snap_state[2] : 0;
	uint64_t eq = m30_tc_snap_state != NULL ? m30_tc_snap_state[3] : 0;
	uint64_t edl = m30_tc_snap_state != NULL ? m30_tc_snap_state[4] : 0;
	uint64_t go = m30_tc_snap_state != NULL ? m30_tc_snap_state[7] : 0;
	uint64_t infl = m30_tc_snap_extra != NULL ? m30_tc_snap_extra[1] : 0;
	uint64_t since = m30_tc_snap_extra != NULL ? m30_tc_snap_extra[2] : 0;
	uint64_t pend = m30_tc_snap_extra != NULL ? m30_tc_snap_extra[3] : 0;
	uint64_t dl = m30_tc_snap != NULL ? m30_tc_snap[13] : 0;
	uint64_t tail = m30_tc_snap != NULL ? m30_tc_snap[15] : 0;
	uint64_t run = m30_tc_snap != NULL ? m30_tc_snap[3] : 0;
	uint64_t fin = m30_tc_snap != NULL ? m30_tc_snap[6] : 0;
	uint64_t busy = m30_tc_snap_extra != NULL ? m30_tc_snap_extra[4] : 0;
	if (busy) {
		/* snapshot_try failed: state fields are stale (zeroed by the
		 * try itself); never print them as if live. */
		armq = soft = hard = eq = edl = go = infl = since = pend = 0;
		dl = tail = run = fin = 0;
	}
	uint64_t late = (armq != 0 && now > hard) ? now - hard : 0;
	uint64_t st0[5] = { 0, 0, 0, 0, 0 };
	if (m30_at_snapshot_stage != NULL) {
		(void)m30_at_snapshot_stage(0, st0);
	}

	/*
	 * A change key that contains now (or the healthy cb counter) changes
	 * every tick and burns the print budget in the first minute.  Print a
	 * fixed low-cadence heartbeat instead, plus bounded prints while a
	 * stuck indicator is set.
	 */
	bool heartbeat = (sweet_wd_ticks % 10) == 0;
	bool stuck = (late != 0) || (infl != 0) || (busy != 0) ||
	    (armq == 0 && pend != 0);
	bool stuck_print = stuck && sweet_wd_changes < SWEET_WD_MAX_CHANGES;
	sweet_wd_last_time = now;
	sweet_wd_last_tick = sweet_wd_ticks;
	if (sweet_wd_ticks < 3 || heartbeat || stuck_print) {
		if (stuck) {
			sweet_wd_changes++;
		}
		IOLog("SWEET WD #%llu now %llu sel %llu cb %llu done %llu dirty %llu/%llu flush %llu present %llu s23 %llu s24 %llu s64 %llu\n",
		    sweet_wd_ticks, now, sweet_trace.calls, sweet_trace.cb_entry,
		    sweet_trace.arm_done, sweet_trace.dirty_set,
		    sweet_trace.dirty_clear, sweet_trace.flush_true,
		    sweet_fb_stats.presents, sweet_trace.sel[23], sweet_trace.sel[24], sweet_trace.sel[64]);
		IOLog("SWEET WD #%llu cpuL %llu intrL %llu expL %llu intr0 %llu exp0 %llu busy %llu\n",
		    sweet_wd_ticks, ac,
		    m30_at_cpu != NULL ? m30_at_cpu[ac][0] : 0,
		    m30_at_cpu != NULL ? m30_at_cpu[ac][1] : 0,
		    m30_at_cpu != NULL ? m30_at_cpu[0][0] : 0,
		    m30_at_cpu != NULL ? m30_at_cpu[0][1] : 0, busy);
		IOLog("SWEET WD #%llu armq %llu eq %llu go %llu soft %llu hard %llu edl %llu late %llu infl %llu since %llu pend %llu\n",
		    sweet_wd_ticks, armq, eq, go, soft, hard, edl, late, infl,
		    infl != 0 ? since : 0, pend);
		IOLog("SWEET WD #%llu dl %llu tail %llu run %llu fin %llu st0 %llu f 0x%llx soft %llu hard %llu\n",
		    sweet_wd_ticks, dl, tail, run, fin, st0[0], st0[3], st0[2],
		    st0[4]);
		IOLog("SWEET PE #%llu enter %u done %u stage %u null %u lastcop %u swdp %u swdr %u sb %u se %u\n",
		    sweet_wd_ticks, (unsigned)sweet_pe_enter, (unsigned)sweet_pe_done,
		    (unsigned)sweet_fb_present_stage, (unsigned)sweet_pe_null,
		    (unsigned)sweet_pe_last_copied, (unsigned)sweet_swap_do_present,
		    (unsigned)sweet_swap_present_ret, (unsigned)sweet_fb_sel_swapbegin,
		    (unsigned)sweet_fb_sel_swapend);
	}
	sweet_wd_ticks++;

	if (sweet_wd_ticks < SWEET_WD_MAX_TICKS && sweet_wd_call != NULL) {
		uint64_t d;
		nanoseconds_to_absolutetime(SWEET_WD_INTERVAL_NS, &d);
		thread_call_enter_delayed(sweet_wd_call, now + d);
	}
}

static void
sweet_wd_start(void)
{
	sweet_wd_call = thread_call_allocate_with_options(&sweet_wd_action,
	    NULL, THREAD_CALL_PRIORITY_HIGH, THREAD_CALL_OPTIONS_ONCE);
	if (sweet_wd_call != NULL) {
		uint64_t d;
		nanoseconds_to_absolutetime(SWEET_WD_INTERVAL_NS, &d);
		thread_call_enter_delayed(sweet_wd_call, mach_absolute_time() + d);
	}
}

/* Copy each enabled layer's surface into the panel memory (no scaling). */
/*
 * A swap only records the frame: copying 10 MB into the panel on every
 * swap (backboardd presents at 60 Hz) took the whole CPU. The vsync timer
 * shows the latest frame every fFlushTicks ticks (boot-arg sweetfb_hz,
 * default 10 Hz).
 */
void
AppleCLCD::swap(const uint8_t *rec)
{
	IOLockLock(fLock);
	memcpy(fPending, rec, SWEET_FB_SWAP_REC_SIZE);
	fDirty = true;
	sweet_trace.swaps++;
	sweet_trace.dirty_set++;
	IOLockUnlock(fLock);
	/* Presentation must not depend solely on the vsync timer: in the
	 * 2026-12-25 pstore the timer callback count froze (cb_entry stuck)
	 * after a swap set fDirty, so flush/present never ran and the panel
	 * stayed black despite live swaps. Flush here, throttled to 60 Hz
	 * and only on trylock success (vsync path remains the usual flusher;
	 * the throttle keeps the copy cost bounded as when this was moved
	 * to the timer). */
	{
		static uint64_t sweet_last_swap_flush;
		uint64_t now = mach_absolute_time();
		uint64_t elapsedNS = 0;
		absolutetime_to_nanoseconds(now - sweet_last_swap_flush, &elapsedNS);
		if (elapsedNS >= 16000000ULL && IOLockTryLock(fLock)) {
			static uint8_t sweet_swap_rec[SWEET_FB_SWAP_REC_SIZE];
			bool doPresent = fDirty && !fPowerOff;
			if (doPresent) {
				memcpy(sweet_swap_rec, fPending, SWEET_FB_SWAP_REC_SIZE);
				fDirty = false;
				sweet_trace.dirty_clear++;
				sweet_last_swap_flush = now;
			}
			IOLockUnlock(fLock);
			if (doPresent) {
				sweet_trace.flush_true++;
				sweet_swap_do_present++;
				if (sweet_swap_do_present <= 16) {
					m30_pe_emit("PE swap", sweet_swap_do_present, (uint32_t)fSwapID, (uint32_t)(get32(sweet_swap_rec, 0x104) & 0xFFFF), 0);
				}
				(void)present(sweet_swap_rec);
				sweet_swap_present_ret++;
				if (sweet_swap_present_ret <= 16) {
					m30_pe_emit("PE ret", sweet_swap_present_ret, sweet_pe_last_copied, sweet_pe_null, 0);
				}
			}
		}
	}
	if ((++sweet_fb_swap_count % 1000) == 0) {
		IOLog("SWEET FB: %llu swaps\n", sweet_fb_swap_count);
	}
}

uint64_t
AppleCLCD::presentEngine(const uint8_t *rec)
{
	/* 0469 presentation engine: Receive/Validate/Acquire/Transfer/Complete.
	 * No console output, no unbounded waits (try-acquire), bounded transfer. */
	uint32_t mask = get32(rec, 0x104);
	uint64_t copied = 0;
	sweet_pe_enter++;
	sweet_fb_present_stage = 0;

	m30c_stats_present(&sweet_fb_stats, (int)fWidth, (int)fHeight, 0,
	    (int)(fRowBytes / 4));
	uint32_t surfaces = 0, layers = 0, invalid = 0, rejected = 0;
	uint64_t px_sum = 0;


	sweet_fb_present_stage = 1;

	if (!fConsolePaused) {
		fConsolePaused = true;
		if (sweet_fb_mute_console) {
			/* Not PE_initialize_console(kPEDisableScreen): its console switch
			 * writes the read-only-late cons_ops_index and panics. */
			sweet_console_muted = 1;
		}
	}
	sweet_fb_present_stage = 2;
	sweet_fb_present_stage = 3;
	sweet_fb_present_stage = 4;

	for (uint32_t layer = 0; layer < SWEET_FB_LAYERS; layer++) {
		uint32_t id = get32(rec, 0x54 + 4 * layer);
		const uint8_t *a = rec + 0x64 + 16 * layer;
		const uint8_t *b = rec + 0xc4 + 16 * layer;
		int32_t sx = (int32_t)get32(a, 0), sy = (int32_t)get32(a, 4);
		int32_t dx = (int32_t)get32(b, 0), dy = (int32_t)get32(b, 4);
		int32_t w = (int32_t)get32(b, 8), h = (int32_t)get32(b, 12);

		if (!(mask & (1u << layer)) || id == 0) {
			continue;
		}
		surfaces++;
		sweet_pe_last_id = id;
		sweet_fb_present_stage = 5;
		SweetSurface *s = sweet_surface_try_copy(id);
		sweet_fb_present_stage = 6;
		if (s == NULL || s == fSurface) {
			if (s == NULL) {
				invalid++;
				sweet_pe_null++;
				m30c_stats_rejected(&sweet_fb_stats);
			}
			OSSafeReleaseNULL(s);
			continue;
		}
		uintptr_t src = s->kernelAddress();
		uint32_t bpe = s->bytesPerElement ? s->bytesPerElement : 4;
		if (w <= 0 || h <= 0) {
			w = (int32_t)s->width;
			h = (int32_t)s->height;
		}
		if (sx < 0 || sy < 0) {
			sx = sy = 0;
		}
		if (dx < 0 || dy < 0) {
			dx = dy = 0;
		}
		/* Logical (presented) display coordinates -> panel coordinates. */
		dx -= fOffX;
		dy -= fOffY;
		if (dx < 0) {
			sx -= dx;
			w += dx;
			dx = 0;
		}
		if (dy < 0) {
			sy -= dy;
			h += dy;
			dy = 0;
		}
		if (w > (int32_t)s->width - sx) {
			w = (int32_t)s->width - sx;
		}
		if (h > (int32_t)s->height - sy) {
			h = (int32_t)s->height - sy;
		}
		if (w > (int32_t)fWidth - dx) {
			w = (int32_t)fWidth - dx;
		}
		if (h > (int32_t)fHeight - dy) {
			h = (int32_t)fHeight - dy;
		}
		uint64_t last = (uint64_t)s->offset + (uint64_t)(sy + h - 1) * s->bytesPerRow +
		    (uint64_t)(sx + w) * 4;
		if (w <= 0 || h <= 0 || s->elementWidth != 1 || s->elementHeight != 1 ||
		    s->memory == NULL || last > s->memory->getLength()) {
			src = 0;
		}
		if (src == 0 || bpe != 4) {
			rejected++;
			m30c_stats_rejected(&sweet_fb_stats);
		}
		if (src != 0 && bpe == 4) {
			/*
			 * M30 v84: compose through the CPU renderer core instead of a
			 * raw memcpy. Opaque pixels are copied exactly as before
			 * (source-over with alpha 255 returns the source pixel);
			 * translucent overlays now blend instead of overwriting.
			 * Geometry was already clipped above, and the core clips
			 * again against both surfaces. Stride is in pixels (bpe 4).
			 */
			uint32_t *dst = (uint32_t *)(fPixels + (uint64_t)dy * fRowBytes +
			    (uint64_t)dx * 4);
			const uint32_t *srcp = (const uint32_t *)(src + s->offset +
			    (uint64_t)sy * s->bytesPerRow + (uint64_t)sx * 4);
			sweet_fb_present_stage = 7;
			uint64_t px = m30c_blit(dst, (int)fWidth, (int)fHeight,
			    (int64_t)(fRowBytes / 4), srcp, (int)s->width, (int)s->height,
			    (int64_t)(s->bytesPerRow / 4), 0, 0, w, h, 1);
			sweet_fb_present_stage = 8;
			copied += px * 4;
			layers++;
			sweet_fb_stats.src_stride = (uint32_t)(s->bytesPerRow / 4);
			sweet_fb_stats.dst_stride = (uint32_t)(fRowBytes / 4);
			if (sweet_fb_stats.layers < 64) {
				px_sum ^= m30c_checksum(dst, w, h, (int64_t)(fRowBytes / 4));
				m30c_stats_layer(&sweet_fb_stats, px_sum);
			} else {
				m30c_stats_layer(&sweet_fb_stats, 0);
			}
		}
		s->release();
	}
	m30c_stats_complete(&sweet_fb_stats);
	sweet_pe_last_copied = (uint32_t)copied;
	sweet_pe_done++;
	if (sweet_pe_done <= 16) {
		m30_pe_emit("PE done", sweet_pe_done, mask, sweet_pe_last_id, (uint32_t)copied);
	}
	sweet_fb_present_stage = 9;
	return copied;
}

uint64_t
AppleCLCD::present(const uint8_t *rec)
{
	return presentEngine(rec);
}
bool
IOMobileFramebufferUserClient::initWithTask(task_t owningTask, void *securityID, UInt32 type)
{
	if (!IOUserClient::initWithTask(owningTask, securityID, type)) {
		return false;
	}
	fTask = owningTask;
	return true;
}

bool
IOMobileFramebufferUserClient::start(IOService *provider)
{
	fFB = OSDynamicCast(AppleCLCD, provider);
	if (fFB == NULL || !IOUserClient::start(provider)) {
		return false;
	}
	fFB->addClient(this);
	return true;
}

IOReturn
IOMobileFramebufferUserClient::clientClose(void)
{
	if (fFB != NULL) {
		fFB->removeClient(this);
		IOLockLock(fFB->fLock);
		mach_port_t old = fPort;
		fPort = MACH_PORT_NULL;
		IOLockUnlock(fFB->fLock);
		if (old != MACH_PORT_NULL) {
			releaseNotificationPort(old);
		}
	}
	terminate();
	return kIOReturnSuccess;
}

IOReturn
IOMobileFramebufferUserClient::registerNotificationPort(mach_port_t port, UInt32 type,
    io_user_reference_t refCon)
{
	static uint64_t reg_seen;
	mach_port_t old;
	if (reg_seen < 16) {
		reg_seen++;
		IOLog("SWEET FB: registerNotificationPort type %u port %d ref 0x%llx\n",
		    type, port != MACH_PORT_NULL, (uint64_t)refCon);
		m30_pe_emit("PE notif", type, (uint32_t)(port != MACH_PORT_NULL), (uint32_t)(uint64_t)refCon, reg_seen);
	}
	IOLockLock(fFB->fLock);
	old = fPort;
	fPort = port;
	if (type < SWEET_FB_NOTIFY_TYPES) {
		if (port == MACH_PORT_NULL) {
			fFunc[type] = 0;
			fRefcon[type] = 0;
		} else {
			/* 20H392 BackBoard registers VSync via registerNotificationPort.
			 * Store refCon as the async callback token; selector 72 may also
			 * set func/refcon on other builds. */
			fFunc[type] = refCon ? refCon : 1;
			fRefcon[type] = refCon;
		}
	}
	IOLockUnlock(fFB->fLock);
	if (old != MACH_PORT_NULL) {
		releaseNotificationPort(old);
	}
	return kIOReturnSuccess;
}

/* Called with the framebuffer lock held. */
void
IOMobileFramebufferUserClient::notify(uint32_t type, const uint64_t *values, uint32_t count)
{
	OSAsyncReference64 ref;

	if (type >= SWEET_FB_NOTIFY_TYPES || fPort == MACH_PORT_NULL) {
		return;
	}
	/* Accept registration from either selector 72 (func+refcon) or
	 * registerNotificationPort (refcon token). */
	io_user_reference_t func = fFunc[type];
	io_user_reference_t refcon = fRefcon[type];
	if (func == 0 && refcon == 0) {
		return;
	}
	bzero(ref, sizeof(ref));
	setAsyncReference64(ref, fPort, (mach_vm_address_t)func, refcon, fTask);
	sendAsyncResult64WithOptions(ref, kIOReturnSuccess, (io_user_reference_t *)values, count,
	    kIOUserNotifyOptionCanDrop);
}

static uint64_t sweet_fb_logged;        /* selectors already logged (< 64) */

IOReturn
IOMobileFramebufferUserClient::externalMethod(uint32_t selector, IOExternalMethodArguments *args,
    __unused IOExternalMethodDispatch *dispatch, __unused OSObject *target,
    __unused void *reference)
{
	IOReturn ret = kIOReturnSuccess;
	uint64_t out[2] = { 0, 0 };
	uint32_t outCount = 0;
	uint32_t seln = sweet_fb_sel_log_count;
	if (seln < 16) {
		sweet_fb_sel_log[seln] = selector;
		sweet_fb_sel_log_count = seln + 1;
	}

	if (selector < 128) {
		sweet_trace.sel[selector]++;
	}
	sweet_trace.calls++;
	if (selector == 17) {
		sweet_trace.in17 = args->structureInputSize;
		sweet_trace.out17 = args->structureOutputSize;
	} else if (selector == 27) {
		sweet_trace.in27 = args->structureInputSize;
		sweet_trace.out27 = args->structureOutputSize;
	}
	/* Report densely enough to survive the 16 KiB ring: first call, every
	 * 32 calls, and on the swap selectors (bounded overall). */
	if ((sweet_trace.calls == 1 || (sweet_trace.calls % 32) == 0 ||
	    selector == 4 || selector == 5 || selector == 6) &&
	    sweet_trace.reports < 128) {
		sweet_trace.reports++;
		sweet_trace.seq++;
		IOLog("SWEET FB: trace #%llu %s sel calls %llu 3:%llu 4:%llu 5:%llu 6:%llu 12:%llu 17:%llu(in %lld out %lld) 27:%llu(in %lld out %lld)\n",
		    sweet_trace.seq, sweet_trace.calls == 1 ? "first" : "cumulative",
		    sweet_trace.calls, sweet_trace.sel[3], sweet_trace.sel[4],
		    sweet_trace.sel[5], sweet_trace.sel[6], sweet_trace.sel[12],
		    sweet_trace.sel[17], sweet_trace.in17, sweet_trace.out17,
		    sweet_trace.sel[27], sweet_trace.in27, sweet_trace.out27);
		IOLog("SWEET FB: trace #%llu sel2 23:%llu 50:%llu 55:%llu 64:%llu 68:%llu 72:%llu 79:%llu 84:%llu swaps %llu dirty %llu/%llu flush %llu ticks %u present %llu col %u tim %u\n",
		    sweet_trace.seq,
		    sweet_trace.sel[23], sweet_trace.sel[50], sweet_trace.sel[55], sweet_trace.sel[64], sweet_trace.sel[68], sweet_trace.sel[72], sweet_trace.sel[79], sweet_trace.sel[84],
		    sweet_trace.swaps, sweet_trace.dirty_set, sweet_trace.dirty_clear,
		    sweet_trace.flush_true, fFB ? fFB->fFlushTicks : 0,
		    sweet_fb_stats.presents, fFB ? fFB->fColorID : 0, fFB ? fFB->fTimingID : 0);
		IOLog("SWEET FB: trace #%llu cb entry %llu locked %llu try %llu done %llu\n",
		    sweet_trace.seq, sweet_trace.cb_entry, sweet_trace.cb_locked,
		    sweet_trace.arm_attempt, sweet_trace.arm_done);
		IOLog("SWEET FB: trace #%llu present_stage %u mute %u\n",
		    sweet_trace.seq, sweet_fb_present_stage, (unsigned)sweet_fb_mute_console);
		IOLog("SWEET FB: trace #%llu pe enter %u done %u null %u lastcop %u swdp %u swdr %u\n",
		    sweet_trace.seq, (unsigned)sweet_pe_enter, (unsigned)sweet_pe_done,
		    (unsigned)sweet_pe_null, (unsigned)sweet_pe_last_copied,
		    (unsigned)sweet_swap_do_present, (unsigned)sweet_swap_present_ret);
		IOLog("SWEET FB: trace #%llu build 0459 seln %u s %u %u %u %u %u %u %u %u\n",
		    sweet_trace.seq, sweet_fb_sel_log_count,
		    sweet_fb_sel_log[0], sweet_fb_sel_log[1], sweet_fb_sel_log[2], sweet_fb_sel_log[3],
		    sweet_fb_sel_log[4], sweet_fb_sel_log[5], sweet_fb_sel_log[6], sweet_fb_sel_log[7]);
		IOLog("SWEET FB: trace #%llu paths sb %u se %u sm23 %u gm64 %u\n",
		    sweet_trace.seq, sweet_fb_sel_swapbegin, sweet_fb_sel_swapend,
		    sweet_fb_sel_setmode23, sweet_fb_sel_getmode64);
		IOLog("SWEET FB: trace #%llu cnputs stage %u count %u\n",
		    sweet_trace.seq, (unsigned)sweet_cnputs_stage, (unsigned)sweet_cnputs_count);
		IOLog("SWEET FB: trace #%llu cb fail %llu tail %llu post %llu off %llu\n",
		    sweet_trace.seq, sweet_trace.arm_fail, sweet_trace.cb_tail,
		    sweet_trace.arm_post, sweet_trace.cb_off);
		IOLog("SWEET FB: trace #%llu lock waits %llu ticks %llu max %llu tryfail %llu\n",
		    sweet_trace.seq, sweet_trace.lock_waits, sweet_trace.lock_ticks,
		    sweet_trace.lock_max, sweet_trace.lock_try_fail);
		int tes_slot = -1;
		if (m30_tes_self != NULL && m30_tes_ctr != NULL) {
			for (int i = 0; i < 8; i++) {
				if (m30_tes_self[i] == (uint64_t)(uintptr_t)m30_fb_vsync_ptr) {
					tes_slot = i;
					break;
				}
			}
		}
		IOLog("SWEET FB: trace #%llu tes slot %d entry %llu match %llu miss %llu\n",
		    sweet_trace.seq, tes_slot,
		    tes_slot >= 0 ? m30_tes_ctr[tes_slot][0] : 0,
		    tes_slot >= 0 ? m30_tes_ctr[tes_slot][3] : 0,
		    tes_slot >= 0 ? m30_tes_ctr[tes_slot][4] : 0);
		IOLog("SWEET FB: trace #%llu tes gate %llu/%llu inv %llu/%llu\n",
		    sweet_trace.seq,
		    tes_slot >= 0 ? m30_tes_ctr[tes_slot][1] : 0,
		    tes_slot >= 0 ? m30_tes_ctr[tes_slot][2] : 0,
		    tes_slot >= 0 ? m30_tes_ctr[tes_slot][5] : 0,
		    tes_slot >= 0 ? m30_tes_ctr[tes_slot][6] : 0);
		IOLog("SWEET FB: trace #%llu tes gen %lld/%lld wake %llu race %llu\n",
		    sweet_trace.seq,
		    tes_slot >= 0 && m30_tes_last_count != NULL ? m30_tes_last_count[tes_slot] : 0,
		    tes_slot >= 0 && m30_tes_last_gen != NULL ? m30_tes_last_gen[tes_slot] : 0,
		    tes_slot >= 0 && m30_tes_wake != NULL ? m30_tes_wake[tes_slot] : 0,
		    tes_slot >= 0 && m30_tes_wake_race != NULL ? m30_tes_wake_race[tes_slot] : 0);
		int tc_busy = 1;
		if (m30_tc_snapshot_try != NULL) {
			tc_busy = m30_tc_snapshot_try() == 0;
		}
		if (tc_busy) {
			IOLog("SWEET FB: trace #%llu tc busy 1\n", sweet_trace.seq);
		} else if (m30_tc_snap != NULL) {
			IOLog("SWEET FB: trace #%llu tc enter %llu locked %llu arm %llu\n",
			    sweet_trace.seq, m30_tc_snap[0], m30_tc_snap[1], m30_tc_snap[2]);
			IOLog("SWEET FB: trace #%llu tc run %llu pend %llu sig %llu\n",
			    sweet_trace.seq, m30_tc_snap[3], m30_tc_snap[4], m30_tc_snap[5]);
			IOLog("SWEET FB: trace #%llu tc fin %llu rs %llu rein %llu/%llu rep %llu\n",
			    sweet_trace.seq, m30_tc_snap[6], m30_tc_snap[7], m30_tc_snap[8],
			    m30_tc_snap[9], m30_tc_snap[10]);
			IOLog("SWEET FB: trace #%llu tc enq d/p %llu/%llu\n",
			    sweet_trace.seq, m30_tc_snap[11], m30_tc_snap[12]);
			IOLog("SWEET FB: trace #%llu tc armq %llu soft %llu hard %llu eq %llu edl %llu ax %llu cpu %llu go %llu\n",
			    sweet_trace.seq,
			    m30_tc_snap_state != NULL ? m30_tc_snap_state[0] : 0,
			    m30_tc_snap_state != NULL ? m30_tc_snap_state[1] : 0,
			    m30_tc_snap_state != NULL ? m30_tc_snap_state[2] : 0,
			    m30_tc_snap_state != NULL ? m30_tc_snap_state[3] : 0,
			    m30_tc_snap_state != NULL ? m30_tc_snap_state[4] : 0,
			    m30_tc_snap_state != NULL ? m30_tc_snap_state[5] : 0,
			    m30_tc_snap_state != NULL ? m30_tc_snap_state[6] : 0,
			    m30_tc_snap_state != NULL ? m30_tc_snap_state[7] : 0);
			IOLog("SWEET FB: trace #%llu tc dl entry %llu early %llu tail %llu/%llu empty %llu nmin %llu cx %llu/%llu/%llu hold %llu@%llu\n",
			    sweet_trace.seq, m30_tc_snap[13], m30_tc_snap[14],
			    m30_tc_snap[15], m30_tc_snap[16], m30_tc_snap[17],
			    m30_tc_snap[18], m30_tc_snap[19], m30_tc_snap[20],
			    m30_tc_snap[21],
			    m30_tc_snap_stage != NULL ? m30_tc_snap_stage[0] : 0,
			    m30_tc_snap_stage != NULL ? m30_tc_snap_stage[1] : 0);
			IOLog("SWEET FB: trace #%llu tc now %llu inflight %llu since %llu pend %llu\n",
			    sweet_trace.seq,
			    m30_tc_snap_extra != NULL ? m30_tc_snap_extra[0] : 0,
			    m30_tc_snap_extra != NULL ? m30_tc_snap_extra[1] : 0,
			    m30_tc_snap_extra != NULL && m30_tc_snap_extra[1] != 0 ? m30_tc_snap_extra[2] : 0,
			    m30_tc_snap_extra != NULL ? m30_tc_snap_extra[3] : 0);
			uint64_t wdnow = m30_tc_snap_extra != NULL ? m30_tc_snap_extra[0] : mach_absolute_time();
			IOLog("SWEET FB: trace #%llu wd tick %llu at %llu age %llu\n",
			    sweet_trace.seq, sweet_wd_last_tick, sweet_wd_last_time,
			    sweet_wd_last_time != 0 && wdnow > sweet_wd_last_time ? wdnow - sweet_wd_last_time : 0);
		}
		if (m30_at_cpu != NULL && m30_at_last != NULL) {
			uint64_t ac = m30_at_last[0] < 8 ? m30_at_last[0] : 0;
			IOLog("SWEET FB: trace #%llu at cpu %llu intr %llu exp %llu early %llu rs %llu pop %llu/%llu/%llu asg %llu/%llu/%llu/%llu cx %llu/%llu\n",
			    sweet_trace.seq, ac,
			    m30_at_cpu[ac][0], m30_at_cpu[ac][1], m30_at_cpu[ac][2],
			    m30_at_cpu[ac][3], m30_at_cpu[ac][4], m30_at_cpu[ac][5],
			    m30_at_cpu[ac][6], m30_at_cpu[ac][7], m30_at_cpu[ac][8],
			    m30_at_cpu[ac][9], m30_at_cpu[ac][10], m30_at_cpu[ac][11],
			    m30_at_cpu[ac][12], m30_at_cpu[ac][13]);
			IOLog("SWEET FB: trace #%llu at last adl %llu h %llu pop %llu expret %llu intr@ %llu cxd %llu hexp %llu\n",
			    sweet_trace.seq, m30_at_last[1], m30_at_last[2],
			    m30_at_last[3], m30_at_last[4], m30_at_last[5],
			    m30_at_last[6], m30_at_last[7]);
			uint64_t st0[5] = { 0, 0, 0, 0, 0 };
			if (m30_at_snapshot_stage != NULL) {
				(void)m30_at_snapshot_stage(0, st0);
			}
			IOLog("SWEET FB: trace #%llu at c0 intr %llu exp %llu st %llu at %llu f 0x%llx soft %llu hard %llu\n",
			    sweet_trace.seq,
			    m30_at_cpu != NULL ? m30_at_cpu[0][0] : 0,
			    m30_at_cpu != NULL ? m30_at_cpu[0][1] : 0,
			    st0[0], st0[1], st0[3], st0[2], st0[4]);
		}
	}
	switch (selector) {
	case kSweetFBGetLayerDefaultSurface:
		out[0] = sweet_surface_port_in_task(fFB->fSurface, fTask);
		outCount = 1;
		break;
	case kSweetFBSwapBegin:
		sweet_fb_sel_swapbegin++;
		IOLockLock(fFB->fLock);
		out[0] = ++fFB->fSwapID;
		IOLockUnlock(fFB->fLock);
		outCount = 1;
		break;
	case kSweetFBSwapEnd: {
		sweet_fb_sel_swapend++;
		uint8_t rec[SWEET_FB_SWAP_REC_SIZE];
		if (args->structureInputDescriptor != NULL ||
		    args->structureInputSize < SWEET_FB_SWAP_REC_SIZE) {
			ret = kIOReturnBadArgument;
			break;
		}
		memcpy(rec, args->structureInput, sizeof(rec));
		fFB->swap(rec);
		break;
	}
	case kSweetFBGetID:
		out[0] = 0;
		outCount = 1;
		break;
	case kSweetFBGetDisplaySize:
		out[0] = fFB->fLogicalW;
		out[1] = fFB->fLogicalH;
		outCount = 2;
		break;
	case kSweetFBIsMainDisplay:
		out[0] = 1;
		outCount = 1;
		break;
	case kSweetFBGetDotPitch:
		out[0] = SWEET_FB_DOT_PITCH;
		outCount = 1;
		break;
	case 23: /* SetDigitalOutMode(colorID, timingID): 20H392 proven ABI */
		sweet_fb_sel_setmode23++;
		if (args->scalarInputCount >= 2) {
			fFB->fColorID = (uint32_t)args->scalarInput[0];
			fFB->fTimingID = (uint32_t)args->scalarInput[1];
			static uint64_t sel23_seen;
			if (sel23_seen++ < 8) {
				IOLog("SWEET FB: sel23 SetDigitalOutMode color %u timing %u\n",
				    fFB->fColorID, fFB->fTimingID);
			}
		}
		break;
	case 24: /* GetSupportedDigitalOutModes (some iOS versions call as ext method) */
	{
		static uint64_t sel24_seen;
		if (sel24_seen++ < 8) {
			IOLog("SWEET FB: sel24 GetSupportedDigitalOutModes called\n");
		}
		/* property-based path is primary; return success with empty/default */
		break;
	}
	case 64: /* GetDigitalOutMode: 40B struct, +4=colorID +8=timingID */
		sweet_fb_sel_getmode64++;
		if (args->structureOutput != NULL && args->structureOutputSize >= 40) {
			bzero(args->structureOutput, 40);
			((uint32_t *)args->structureOutput)[1] = fFB->fColorID;
			((uint32_t *)args->structureOutput)[2] = fFB->fTimingID;
			static uint64_t sel64_seen;
			if (sel64_seen++ < 8) {
				IOLog("SWEET FB: sel64 GetDigitalOutMode color %u timing %u\n",
				    fFB->fColorID, fFB->fTimingID);
			}
		}
		break;
	case kSweetFBNotifications: {
		static uint64_t ntf_seen;
		if (ntf_seen < 16) {
			ntf_seen++;
			IOLog("SWEET FB: sel72 scalars %u v0 %llu v1 %llu v2 %llu\n",
			    args->scalarInputCount,
			    args->scalarInputCount > 0 ? (uint64_t)args->scalarInput[0] : 0ULL,
			    args->scalarInputCount > 1 ? (uint64_t)args->scalarInput[1] : 0ULL,
			    args->scalarInputCount > 2 ? (uint64_t)args->scalarInput[2] : 0ULL);
		}
		if (args->scalarInputCount >= 3 && args->scalarInput[2] < SWEET_FB_NOTIFY_TYPES) {
			uint32_t type = (uint32_t)args->scalarInput[2];
			IOLockLock(fFB->fLock);
			fFunc[type] = args->scalarInput[0];
			fRefcon[type] = args->scalarInput[1];
			IOLockUnlock(fFB->fLock);
			char name[32];
			proc_selfname(name, sizeof(name));
			IOLog("SWEET FB: %s notifications type %u %s\n", name, type,
			    args->scalarInput[0] ? "on" : "off");
		}
		break;
	}
	case kSweetFBRequestPowerChange:
		if (args->scalarInputCount >= 1) {
			bool off = args->scalarInput[0] == 0;
#if defined(ARM64_BOARD_CONFIG_A5XELTE)
			int keep_on = 0;
			if (off && PE_parse_boot_argn("a5fb_keep_on", &keep_on, sizeof(keep_on)) && keep_on) {
				IOLog("A5XELTE FB: display-off request ignored (a5fb_keep_on)\n");
				break;
			}
#endif
			IOLockLock(fFB->fLock);
			if (off != fFB->fPowerOff) {
				fFB->fPowerOff = off;
				fFB->fFadeStep = 0;
				fFB->fDirty = true;     /* on: redraw the latest frame */
				sweet_trace.dirty_set++;
			}
			IOLockUnlock(fFB->fLock);
			IOLog("SWEET FB: display %s\n", off ? "off" : "on");
		}
		break;
	case kSweetFBSwapWait:
	default:
		break;
	}

	for (uint32_t i = 0; i < args->scalarOutputCount; i++) {
		args->scalarOutput[i] = i < outCount ? out[i] : 0;
	}
	if (args->structureOutputDescriptor == NULL && args->structureOutput != NULL && selector != 64) {
		bzero(args->structureOutput, args->structureOutputSize);
	}
	if (selector >= 64 || !(sweet_fb_logged & (1ULL << selector))) {
		if (selector < 64) {
			sweet_fb_logged |= 1ULL << selector;
		}
		char name[32];
		proc_selfname(name, sizeof(name));
		IOLog("SWEET FB: %s sel %u in %u/%u out %u/%u -> 0x%x\n", name, selector,
		    args->scalarInputCount, args->structureInputSize,
		    args->scalarOutputCount, args->structureOutputSize, ret);
	}
	return ret;
}
#endif /* SWEET || A5XELTE */
