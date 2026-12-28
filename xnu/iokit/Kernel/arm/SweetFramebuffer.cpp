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
#define SWEET_FB_NOTIFY_TYPES           8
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
	uint32_t      fColorID;       /* selector 64 +4 / selector 23 arg1 (proven) */
	uint32_t      fTimingID;      /* selector 64 +8 / selector 23 arg2 (proven) */

	bool start(IOService *provider) APPLE_KEXT_OVERRIDE;
	void addClient(IOMobileFramebufferUserClient *client);
	void removeClient(IOMobileFramebufferUserClient *client);
	void swap(const uint8_t *rec);
	uint64_t present(const uint8_t *rec);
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
#if defined(ARM64_BOARD_CONFIG_M30LTE)
extern volatile uint32_t sweet_fb_present_active;
#endif
static volatile uint32_t sweet_fb_present_stage;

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
	fColorID = 1;
	fTimingID = 1;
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
	uint64_t now = mach_absolute_time();
	uint64_t count = ++fb->fVsyncCount;
	uint64_t values[6] = {
		(uint32_t)count, (uint32_t)(count >> 32),
		(uint32_t)now, (uint32_t)(now >> 32),
		0, 0,
	};

	IOLockLock(fb->fLock);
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
		sender->setTimeoutUS(SWEET_FB_VSYNC_US);
		return;
	}
	bool flush = fb->fDirty && (count % fb->fFlushTicks) == 0;
	uint8_t *rec = NULL;
	if (flush) {
		rec = (uint8_t *)IOMallocData(SWEET_FB_SWAP_REC_SIZE);
		if (rec != NULL) {
			memcpy(rec, fb->fPending, SWEET_FB_SWAP_REC_SIZE);
			fb->fDirty = false;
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
		IOFreeData(rec, SWEET_FB_SWAP_REC_SIZE);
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
	sender->setTimeoutUS(SWEET_FB_VSYNC_US);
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

static uint32_t sweet_fb_swaps_logged;
static uint32_t sweet_fb_present_entry_logged;
static uint32_t sweet_fb_present_exit_logged;
static uint64_t sweet_fb_swap_count;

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
				sweet_last_swap_flush = now;
			}
			IOLockUnlock(fLock);
			if (doPresent) {
				(void)present(sweet_swap_rec);
			}
		}
	}
	if ((++sweet_fb_swap_count % 1000) == 0) {
		IOLog("SWEET FB: %llu swaps\n", sweet_fb_swap_count);
	}
}

uint64_t
AppleCLCD::present(const uint8_t *rec)
{
	uint32_t mask = get32(rec, 0x104);
	uint64_t copied = 0;
	uint32_t processed = 0;
	static uint32_t sweet_fb_present_layer_logged;
	static uint32_t sweet_fb_present_copy_logged;
	static uint32_t sweet_fb_present_kaddr_logged;
	static uint32_t sweet_fb_present_bounds_logged;
	static uint32_t sweet_fb_present_blit_logged;

	if (sweet_fb_present_entry_logged < 16) {
		sweet_fb_present_entry_logged++;
		IOLog("SWEET FB: present enter swapid=%u mask=0x%x ids=%u,%u,%u,%u\n",
		    get32(rec, 0x50), mask,
		    get32(rec, 0x54), get32(rec, 0x58), get32(rec, 0x5c), get32(rec, 0x60));
	}
	{
		static uint32_t sweet_fb_present_console_logged;
#if defined(ARM64_BOARD_CONFIG_M30LTE)
		sweet_fb_present_active = 1;
#endif
		if (sweet_fb_present_console_logged < 16) {
			sweet_fb_present_console_logged++;
			IOLog("SWEET FB: present console-before swapid=%u paused=%d\n",
			    get32(rec, 0x50), fConsolePaused);
		}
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
		if (sweet_fb_present_console_logged < 32) {
			sweet_fb_present_console_logged++;
			IOLog("SWEET FB: present console-after swapid=%u paused=%d\n",
			    get32(rec, 0x50), fConsolePaused);
		}
	sweet_fb_present_stage = 3;
#if defined(ARM64_BOARD_CONFIG_M30LTE)
		sweet_fb_present_active = 0;
#endif
	}

	for (uint32_t layer = 0; layer < SWEET_FB_LAYERS; layer++) {
		static uint32_t sweet_fb_present_loop_logged;
		if (sweet_fb_present_loop_logged < 16) {
			sweet_fb_present_loop_logged++;
			IOLog("SWEET FB: present loop layer=%u swapid=%u\n", layer, get32(rec, 0x50));
		}
		uint32_t id = get32(rec, 0x54 + 4 * layer);
		const uint8_t *a = rec + 0x64 + 16 * layer;
		const uint8_t *b = rec + 0xc4 + 16 * layer;
		int32_t sx = (int32_t)get32(a, 0), sy = (int32_t)get32(a, 4);
		int32_t dx = (int32_t)get32(b, 0), dy = (int32_t)get32(b, 4);
		int32_t w = (int32_t)get32(b, 8), h = (int32_t)get32(b, 12);

		if (!(mask & (1u << layer)) || id == 0) {
			continue;
		}
		processed++;
		if (sweet_fb_present_layer_logged < 16) {
			sweet_fb_present_layer_logged++;
			IOLog("SWEET FB: present layer swapid=%u layer=%u id=%u a=%d,%d %ux%u b=%d,%d %dx%d\n",
			    get32(rec, 0x50), layer, id, sx, sy, get32(a, 8), get32(a, 12), dx, dy, w, h);
		}
		if (sweet_fb_present_copy_logged < 16) {
			sweet_fb_present_copy_logged++;
			IOLog("SWEET FB: present copy-before id=%u\n", id);
		}
		SweetSurface *s = sweet_surface_copy(id);
		if (sweet_fb_present_copy_logged < 32) { /* one after per before */
			sweet_fb_present_copy_logged++;
			IOLog("SWEET FB: present copy-after id=%u s=%p\n", id, s);
		}
		if (sweet_fb_swaps_logged < 16) {
			sweet_fb_swaps_logged++;
			IOLog("SWEET FB: swap %u layer %u surface %u %ux%u fmt 0x%x bpr %u a %d,%d %ux%u b %d,%d %dx%d\n",
			    get32(rec, 0x50), layer, id, s ? s->width : 0, s ? s->height : 0,
			    s ? s->pixelFormat : 0, s ? s->bytesPerRow : 0, sx, sy, get32(a, 8),
			    get32(a, 12), dx, dy, w, h);
		}
		if (s == NULL || s == fSurface) {
			OSSafeReleaseNULL(s);
			continue;
		}
		if (sweet_fb_present_kaddr_logged < 16) {
			sweet_fb_present_kaddr_logged++;
			IOLog("SWEET FB: present kaddr-before id=%u\n", id);
		}
		uintptr_t src = s->kernelAddress();
		if (sweet_fb_present_kaddr_logged < 32) {
			sweet_fb_present_kaddr_logged++;
			IOLog("SWEET FB: present kaddr-after id=%u src=%p mem=%p len=%llu off=%u bpr=%u bpe=%u %ux%u fmt=0x%x\n",
			    id, (void *)src, s->memory, s->memory ? (unsigned long long)s->memory->getLength() : 0ULL,
			    s->offset, s->bytesPerRow, s->bytesPerElement, s->width, s->height, s->pixelFormat);
		}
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
		bool bounds_ok = !(w <= 0 || h <= 0 || s->elementWidth != 1 || s->elementHeight != 1 ||
		    s->memory == NULL || last > s->memory->getLength());
		if (sweet_fb_present_bounds_logged < 16) {
			sweet_fb_present_bounds_logged++;
			IOLog("SWEET FB: present bounds id=%u ok=%d w=%d h=%d sx=%d sy=%d dx=%d dy=%d bpe=%u ew=%u eh=%u last=%llu memlen=%llu\n",
			    id, bounds_ok, w, h, sx, sy, dx, dy, bpe, s->elementWidth, s->elementHeight,
			    (unsigned long long)last, s->memory ? (unsigned long long)s->memory->getLength() : 0ULL);
		}
		if (!bounds_ok) {
			src = 0;
		}
		if (src != 0 && bpe == 4) {
			if (sweet_fb_present_blit_logged < 16) {
				sweet_fb_present_blit_logged++;
				IOLog("SWEET FB: present blit-before id=%u w=%d h=%d dst=%p src=%p rowBytes=%u surfBpr=%u\n",
				    id, w, h, (void *)fPixels, (void *)src, fRowBytes, s->bytesPerRow);
			}
			copied += (uint64_t)w * (uint64_t)h * 4;
			for (int32_t y = 0; y < h; y++) {
				memcpy((void *)(fPixels + (uint64_t)(dy + y) * fRowBytes + (uint64_t)dx * 4),
				    (const void *)(src + s->offset + (uint64_t)(sy + y) * s->bytesPerRow + (uint64_t)sx * 4),
				    (size_t)w * 4);
			}
			if (sweet_fb_present_blit_logged < 32) {
				sweet_fb_present_blit_logged++;
				IOLog("SWEET FB: present blit-after id=%u copied=%llu\n", id, (unsigned long long)copied);
			}
		}
		s->release();
	}
	if (sweet_fb_present_exit_logged < 16) {
		sweet_fb_present_exit_logged++;
		IOLog("SWEET FB: present exit swapid=%u layers=%u bytes=%llu\n",
		    get32(rec, 0x50), processed, copied);
	}
	return copied;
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
IOMobileFramebufferUserClient::registerNotificationPort(mach_port_t port, __unused UInt32 type,
    __unused io_user_reference_t refCon)
{
	mach_port_t old;
	IOLockLock(fFB->fLock);
	old = fPort;
	fPort = port;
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

	if (type >= SWEET_FB_NOTIFY_TYPES || fFunc[type] == 0 || fPort == MACH_PORT_NULL) {
		return;
	}
	bzero(ref, sizeof(ref));
	setAsyncReference64(ref, fPort, (mach_vm_address_t)fFunc[type], fRefcon[type], fTask);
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

	switch (selector) {
	case kSweetFBGetLayerDefaultSurface:
		out[0] = sweet_surface_port_in_task(fFB->fSurface, fTask);
		outCount = 1;
		break;
	case kSweetFBSwapBegin:
		IOLockLock(fFB->fLock);
		out[0] = ++fFB->fSwapID;
		IOLockUnlock(fFB->fLock);
		outCount = 1;
		break;
	case kSweetFBSwapEnd: {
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
	case 17: /* GetCapabilities or similar - returns 3084 bytes */
		if (args->structureOutputDescriptor != NULL && args->structureOutputSize >= 0xC0C) {
			/* Fill the structure with zeros for now - selector 17 */
			bzero(args->structureOutput, 0xC0C);
		}
		break;
	case 23: /* SetDigitalOutMode: (colorID, timingID) - proven kernel ABI */
		if (args->scalarInputCount >= 2) {
			fFB->fColorID = (uint32_t)args->scalarInput[0];
			fFB->fTimingID = (uint32_t)args->scalarInput[1];
		}
		break;
	case 27: /* GetMatrix or similar - returns 3084 bytes */
		if (args->structureOutputDescriptor != NULL && args->structureOutputSize >= 0xC0C) {
			/* Fill the structure with zeros for now */
			bzero(args->structureOutput, 0xC0C);
		}
		break;
	case 64: /* GetDigitalOutMode: 40-byte struct; +4=colorID, +8=timingID (proven 20H392 ABI) */
		if (args->structureOutput != NULL && args->structureOutputSize >= 40) {
			bzero(args->structureOutput, 40);
			((uint32_t *)args->structureOutput)[1] = fFB->fColorID;
			((uint32_t *)args->structureOutput)[2] = fFB->fTimingID;
		}
		break;
	case kSweetFBNotifications:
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
