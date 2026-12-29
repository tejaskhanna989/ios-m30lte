/*
 * Copyright (c) 2000-2020 Apple Inc. All rights reserved.
 *
 * This file contains the low-level serial drivers used on ARM/ARM64 devices.
 * The generic serial console code in osfmk/console/serial_console.c will call
 * into this code to transmit and receive serial data.
 *
 * Logging can be performed on multiple serial interfaces at once through a
 * method called serial multiplexing. This is implemented by enumerating which
 * serial interfaces are available on boot and registering them into a linked
 * list of interfaces pointed to by gPESF. When outputting or receiving
 * characters, each interface is queried in turn.
 *
 * Please view doc/arm_serial.md for an in-depth description of these drivers.
 */
#include <kern/clock.h>
#include <kern/debug.h>
#include <libkern/OSBase.h>
#include <libkern/section_keywords.h>
#include <mach/mach_time.h>
#include <machine/atomic.h>
#include <machine/machine_routines.h>
#include <pexpert/pexpert.h>
#include <pexpert/protos.h>
#include <pexpert/device_tree.h>
#include <pexpert/arm/consistent_debug.h>
#include <pexpert/arm64/board_config.h>
#include <arm64/proc_reg.h>
#include <arm64/sweet_early.h>
#include <pexpert/arm/protos.h>
#include <kern/sched_prim.h>
#if HIBERNATION
#include <machine/pal_hibernate.h>
#endif /* HIBERNATION */

struct pe_serial_functions {
	/* Initialize the underlying serial hardware. */
	void (*init) (void);

	/* Return a non-zero value if the serial interface is ready to send more data. */
	unsigned int (*transmit_ready) (void);

	/* Write a single byte of data to serial. */
	void (*transmit_data) (uint8_t c);

	/* Return a non-zero value if there's a byte of data available. */
	unsigned int (*receive_ready) (void);

	/* Read a single byte from serial. */
	uint8_t (*receive_data) (void);

	/* Enables IRQs from this device. */
	void (*enable_irq) (void);

	/* Disables IRQs from this device and reports whether IRQs were enabled. */
	bool (*disable_irq) (void);

	/* Clears this device's IRQs targeting this agent, returning true if at least one IRQ was cleared. */
	bool (*acknowledge_irq) (void);

	/**
	 * Whether this serial driver can handle irqs. This value should be set by
	 * querying the device tree to see if the serial device has interrupts
	 * associated with it.
	 *
	 * For a device to support IRQs:
	 *   - enable_irq, disable_irq, and acknowledge_irq must be non-null
	 *   - The AppleSerialShim kext must be able to match to the serial device
	 *     in the IORegistry and call serial_enable_irq with the proper
	 *     serial_device_t
	 *   - The device tree entry for the serial device should have an interrupt
	 *     associated with it.
	 */
	bool has_irq;

	/* enum identifying which serial device these functions belong to. */
	serial_device_t device;

	/* Pointer to the next serial interface in the linked-list. */
	struct pe_serial_functions *next;
};

MARK_AS_HIBERNATE_DATA_CONST_LATE static struct pe_serial_functions* gPESF = NULL;

/**
 * Whether uart has been initialized already. This value is kept across a
 * sleep/wake cycle so we know we need to reinitialize when serial_init is
 * called again after wake.
 */
MARK_AS_HIBERNATE_DATA static bool uart_initted = false;

/* Whether uart should run in simple mode that works during hibernation resume. */
MARK_AS_HIBERNATE_DATA static bool uart_hibernation = false;

/** Set <=> transmission is authorized.
 * Always set, unless SERIALMODE_ON_DEMAND is provided at boot,
 * and no data has yet been received.
 * Originaly meant to be a per-pe_serial_functions variable,
 * but the data protection on the structs prevents it. */
static bool serial_do_transmit = 1;

/**
 * Used to track if all IRQs have been initialized. Each bit of this variable
 * represents whether or not a serial device that reports supporting IRQs has
 * been initialized yet (1 -> not initialized, 0 -> initialized)
 */
static uint32_t serial_irq_status = 0;

/**
 * Set by the 'disable-uart-irq' boot-arg to force serial IRQs into polling mode
 * by preventing the serial driver shim kext from registering itself with
 * serial_enable_irq.
 */
static bool disable_uart_irq = 0;

/**
 * Indicates whether or not a given device's irqs have been set up by calling
 * serial_enable_irq for that particular device.
 *
 * @param device_fns Serial functions for the device that is being checked
 * @return Whether or not the irqs have been initialized for that device
 */
static bool
irq_initialized(struct pe_serial_functions *device_fns)
{
	return (serial_irq_status & device_fns->device) == 0;
}

/**
 * Indicates whether or not a given device supports irqs and if they are ready
 * to be used.
 *
 * @param device_fns Serial functions for the device that is being checked
 * @return Whether or not the device can and will send IRQs.
 */
static bool
irq_available_and_ready(struct pe_serial_functions *device_fns)
{
	return device_fns->has_irq && irq_initialized(device_fns);
}

/**
 * Searches through the global serial functions list and returns the serial function for a particular device
 *
 * @param device The device identifier to search for
 * @return Serial functions for the specified device
 */
static struct pe_serial_functions *
get_serial_functions(serial_device_t device)
{
	struct pe_serial_functions *fns = gPESF;
	while (fns != NULL) {
		if (fns->device == device) {
			return fns;
		}
		fns = fns->next;
	}
	return NULL;
}

/**
 * The action to take when polling and waiting for a serial device to be ready
 * for output. On ARM64, takes a WFE because the WFE timeout will wake us up in
 * the worst case. On ARMv7 devices, we need to hot poll.
 */
static void
serial_poll(void)
{
	#if __arm64__
	__builtin_arm_wfe();
	#endif
}

/**
 * This ensures that if we have a future product that supports hibernation, but
 * doesn't support either UART serial or dock-channels, then hibernation will
 * gracefully fall back to the serial method that is supported.
 */
#if HIBERNATION || defined(APPLE_UART)
MARK_AS_HIBERNATE_DATA static volatile apple_uart_registers_t *apple_uart_registers = 0;
#endif /* HIBERNATION || defined(APPLE_UART) */

#if HIBERNATION || defined(DOCKCHANNEL_UART)
MARK_AS_HIBERNATE_DATA static vm_offset_t dockchannel_uart_base = 0;
#endif /* HIBERNATION || defined(DOCKCHANNEL_UART) */

/*****************************************************************************/

#ifdef APPLE_UART
static int32_t dt_sampling  = -1;
static int32_t dt_ubrdiv    = -1;

static void apple_uart_set_baud_rate(uint32_t baud_rate);

/**
 * The Apple UART is configured to use 115200-8-N-1 communication.
 */
static void
apple_uart_init(void)
{
	ucon_t ucon = { .raw = 0 };
	// Use NCLK (which is constant) instead of PCLK (which is variable).
	ucon.clock_selection = UCON_CLOCK_SELECTION_NCLK;
	ucon.transmit_mode = UCON_TRANSMIT_MODE_INTERRUPT_OR_POLLING;
	ucon.receive_mode = UCON_RECEIVE_MODE_INTERRUPT_OR_POLLING;
	apple_uart_registers->ucon = ucon;

	// Configure 8-N-1 communication.
	ulcon_t ulcon = { .raw = 0 };
	ulcon.word_length = ULCON_WORD_LENGTH_8_BITS;
	ulcon.parity_mode = ULCON_PARITY_MODE_NONE;
	ulcon.number_of_stop_bits = ULCON_STOP_BITS_1;
	apple_uart_registers->ulcon = ulcon;

	apple_uart_set_baud_rate(115200);

	// Enable and reset FIFOs.
	ufcon_t ufcon = { .raw = 0 };
	ufcon.fifo_enable = 1;
	ufcon.tx_fifo_reset = 1;
	ufcon.rx_fifo_reset = 1;
	apple_uart_registers->ufcon = ufcon;
}

static void
apple_uart_enable_irq(void)
{
	// Set the Tx FIFO interrupt trigger level to 0 bytes so interrupts occur when
	// the Tx FIFO is completely empty; this leads to higher Tx throughput.
	apple_uart_registers->ufcon.tx_fifo_interrupt_trigger_level_dma_watermark = UFCON_TX_FIFO_ITL_0_BYTES;

	// Enable Tx interrupts.
	apple_uart_registers->ucon.transmit_interrupt = 1;
}

static bool
apple_uart_disable_irq(void)
{
	/* Disables Tx interrupts */
	ucon_t ucon = apple_uart_registers->ucon;
	const bool irqs_were_enabled = ucon.transmit_interrupt;

	if (irqs_were_enabled) {
		ucon.transmit_interrupt = 0;
		apple_uart_registers->ucon = ucon;
	}

	return irqs_were_enabled;
}

static bool
apple_uart_ack_irq(void)
{
	apple_uart_registers->utrstat.transmit_interrupt_status = 1;
	return true;
}

static void
apple_uart_drain_fifo(void)
{
	while (({
		ufstat_t ufstat = apple_uart_registers->ufstat;
		ufstat.tx_fifo_full || ufstat.tx_fifo_count;
	})) {
		serial_poll();
	}
}

static void
apple_uart_set_baud_rate(uint32_t baud_rate)
{
	uint32_t div = 0;
	const uint32_t uart_clock = (uint32_t)gPEClockFrequencyInfo.fix_frequency_hz;
	uint32_t sample_rate = 16;

	if (baud_rate < 300) {
		baud_rate = 9600;
	}

	if (dt_sampling != -1) {
		// Use the sampling rate specified in the Device Tree
		sample_rate = dt_sampling & 0xf;
	}

	if (dt_ubrdiv != -1) {
		// Use the ubrdiv specified in the Device Tree
		div = dt_ubrdiv & 0xffff;
	} else {
		// Calculate ubrdiv. UBRDIV = (SourceClock / (BPS * Sample Rate)) - 1
		div = uart_clock / (baud_rate * sample_rate);

		uint32_t actual_baud = uart_clock / ((div + 0) * sample_rate);
		uint32_t baud_low    = uart_clock / ((div + 1) * sample_rate);

		// Adjust div to get the closest target baudrate
		if ((baud_rate - baud_low) > (actual_baud - baud_rate)) {
			div--;
		}
	}

	ubrdiv_t ubrdiv = apple_uart_registers->ubrdiv;
	ubrdiv.sample_rate = 16 - sample_rate;
	ubrdiv.ubr_div = div;
	apple_uart_registers->ubrdiv = ubrdiv;
}

MARK_AS_HIBERNATE_TEXT static unsigned int
apple_uart_transmit_ready(void)
{
	return !apple_uart_registers->ufstat.tx_fifo_full;
}

MARK_AS_HIBERNATE_TEXT static void
apple_uart_transmit_data(uint8_t c)
{
	apple_uart_registers->utxh.txdata = c;
}

static unsigned int
apple_uart_receive_ready(void)
{
	const ufstat_t ufstat = apple_uart_registers->ufstat;
	return ufstat.rx_fifo_full || ufstat.rx_fifo_count;
}

static uint8_t
apple_uart_receive_data(void)
{
	return apple_uart_registers->urxh.rxdata;
}

MARK_AS_HIBERNATE_DATA_CONST_LATE
static struct pe_serial_functions apple_serial_functions =
{
	.init = apple_uart_init,
	.transmit_ready = apple_uart_transmit_ready,
	.transmit_data = apple_uart_transmit_data,
	.receive_ready = apple_uart_receive_ready,
	.receive_data = apple_uart_receive_data,
	.enable_irq = apple_uart_enable_irq,
	.disable_irq = apple_uart_disable_irq,
	.acknowledge_irq = apple_uart_ack_irq,
	.device = SERIAL_APPLE_UART
};

#endif /* APPLE_UART */

/*****************************************************************************/

#ifdef DOCKCHANNEL_UART
#define DOCKCHANNEL_WR_MAX_STALL_US (30*1000)

static vm_offset_t      dock_agent_base;
static uint32_t         max_dockchannel_drain_period;
static uint64_t         dockchannel_drain_deadline;  // Deadline for external agent to drain before a software drain occurs
static bool             use_sw_drain;
static uint32_t         dock_wstat_mask;
static uint64_t         prev_dockchannel_spaces;        // Previous w_stat level of the DockChannel.
static uint64_t         dockchannel_stall_grace;
MARK_AS_HIBERNATE_DATA static bool     use_sw_drain;
MARK_AS_HIBERNATE_DATA static uint32_t dock_wstat_mask;

// forward reference
static struct pe_serial_functions dockchannel_serial_functions;

//=======================
// Local funtions
//=======================

static int
dockchannel_drain_on_stall()
{
	// Called when DockChannel runs out of spaces.
	// Check if the DockChannel reader has stalled. If so, empty the DockChannel ourselves.
	// Return number of bytes drained.

	if (mach_absolute_time() >= dockchannel_drain_deadline) {
		// It's been more than DOCKCHANEL_WR_MAX_STALL_US and nobody read from the FIFO
		// Drop a character.
		(void)rDOCKCHANNELS_DOCK_RDATA1(DOCKCHANNEL_UART_CHANNEL);
		os_atomic_inc(&prev_dockchannel_spaces, relaxed);
		return 1;
	}
	return 0;
}

static void
dockchannel_clear_intr(void)
{
	rDOCKCHANNELS_AGENT_AP_INTR_CTRL &= ~(0x3);
	rDOCKCHANNELS_AGENT_AP_INTR_STATUS |= 0x3;
	rDOCKCHANNELS_AGENT_AP_ERR_INTR_CTRL &= ~(0x3);
	rDOCKCHANNELS_AGENT_AP_ERR_INTR_STATUS |= 0x3;
}

static bool
dockchannel_disable_irq(void)
{
	const uint32_t ap_intr_ctrl = rDOCKCHANNELS_AGENT_AP_INTR_CTRL;
	const bool irqs_were_enabled = ap_intr_ctrl & 0x1;
	if (irqs_were_enabled) {
		rDOCKCHANNELS_AGENT_AP_INTR_CTRL = ap_intr_ctrl & ~(0x1);
	}
	return irqs_were_enabled;
}

static void
dockchannel_enable_irq(void)
{
	// set interrupt to be when fifo has 255 empty
	rDOCKCHANNELS_DEV_WR_WATERMARK(DOCKCHANNEL_UART_CHANNEL) = 0xFF;
	rDOCKCHANNELS_AGENT_AP_INTR_CTRL |= 0x1;
}

static bool
dockchannel_ack_irq(void)
{
	/* First check if the IRQ is for the kernel */
	if (rDOCKCHANNELS_AGENT_AP_INTR_STATUS & 0x1) {
		rDOCKCHANNELS_AGENT_AP_INTR_STATUS |= 0x1;
		return true;
	}
	return false;
}

MARK_AS_HIBERNATE_TEXT static void
dockchannel_transmit_data(uint8_t c)
{
	rDOCKCHANNELS_DEV_WDATA1(DOCKCHANNEL_UART_CHANNEL) = (unsigned)c;

	if (use_sw_drain && !uart_hibernation) {
		os_atomic_dec(&prev_dockchannel_spaces, relaxed); // After writing a byte we have one fewer space than previously expected.
	}
}

static unsigned int
dockchannel_receive_ready(void)
{
	return rDOCKCHANNELS_DEV_RDATA0(DOCKCHANNEL_UART_CHANNEL) & 0x7f;
}

static uint8_t
dockchannel_receive_data(void)
{
	return (uint8_t)((rDOCKCHANNELS_DEV_RDATA1(DOCKCHANNEL_UART_CHANNEL) >> 8) & 0xff);
}

MARK_AS_HIBERNATE_TEXT static unsigned int
dockchannel_transmit_ready(void)
{
	uint32_t spaces = rDOCKCHANNELS_DEV_WSTAT(DOCKCHANNEL_UART_CHANNEL) & dock_wstat_mask;

	if (!uart_hibernation) {
		if (use_sw_drain) {
			if (spaces > prev_dockchannel_spaces) {
				// More spaces showed up. That can only mean someone read the FIFO.
				// Note that if the DockFIFO is empty we cannot tell if someone is listening,
				// we can only give them the benefit of the doubt.
				dockchannel_drain_deadline = mach_absolute_time() + dockchannel_stall_grace;
			}
			prev_dockchannel_spaces = spaces;
			return spaces || dockchannel_drain_on_stall();
		}
	}

	return spaces;
}

static void
dockchannel_init(void)
{
	if (use_sw_drain) {
		nanoseconds_to_absolutetime(DOCKCHANNEL_WR_MAX_STALL_US * NSEC_PER_USEC, &dockchannel_stall_grace);
	}

	// Clear all interrupt enable and status bits
	dockchannel_clear_intr();

	// Setup DRAIN timer
	rDOCKCHANNELS_DEV_DRAIN_CFG(DOCKCHANNEL_UART_CHANNEL) = max_dockchannel_drain_period;

	// Drain timer doesn't get loaded with value from drain period register if fifo
	// is already full. Drop a character from the fifo.
	rDOCKCHANNELS_DOCK_RDATA1(DOCKCHANNEL_UART_CHANNEL);
}

MARK_AS_HIBERNATE_DATA_CONST_LATE
static struct pe_serial_functions dockchannel_serial_functions =
{
	.init = dockchannel_init,
	.transmit_ready = dockchannel_transmit_ready,
	.transmit_data = dockchannel_transmit_data,
	.receive_ready = dockchannel_receive_ready,
	.receive_data = dockchannel_receive_data,
	.enable_irq = dockchannel_enable_irq,
	.disable_irq = dockchannel_disable_irq,
	.acknowledge_irq = dockchannel_ack_irq,
	.device = SERIAL_DOCKCHANNEL
};

#endif /* DOCKCHANNEL_UART */

/****************************************************************************/
#ifdef PI3_UART
vm_offset_t pi3_gpio_base_vaddr = 0;
vm_offset_t pi3_aux_base_vaddr = 0;
static unsigned int
pi3_uart_tr0(void)
{
	return (unsigned int) BCM2837_GET32(BCM2837_AUX_MU_LSR_REG_V) & 0x20;
}

static void
pi3_uart_td0(uint8_t c)
{
	BCM2837_PUT32(BCM2837_AUX_MU_IO_REG_V, (uint32_t) c);
}

static unsigned int
pi3_uart_rr0(void)
{
	return (unsigned int) BCM2837_GET32(BCM2837_AUX_MU_LSR_REG_V) & 0x01;
}

static uint8_t
pi3_uart_rd0(void)
{
	return (uint8_t) BCM2837_GET32(BCM2837_AUX_MU_IO_REG_V);
}

static void
pi3_uart_init(void)
{
	// Scratch variable
	uint32_t i;

	// Reset mini uart registers
	BCM2837_PUT32(BCM2837_AUX_ENABLES_V, 1);
	BCM2837_PUT32(BCM2837_AUX_MU_CNTL_REG_V, 0);
	BCM2837_PUT32(BCM2837_AUX_MU_LCR_REG_V, 3);
	BCM2837_PUT32(BCM2837_AUX_MU_MCR_REG_V, 0);
	BCM2837_PUT32(BCM2837_AUX_MU_IER_REG_V, 0);
	BCM2837_PUT32(BCM2837_AUX_MU_IIR_REG_V, 0xC6);
	BCM2837_PUT32(BCM2837_AUX_MU_BAUD_REG_V, 270);

	i = (uint32_t)BCM2837_FSEL_REG(14);
	// Configure GPIOs 14 & 15 for alternate function 5
	i &= ~(BCM2837_FSEL_MASK(14));
	i |= (BCM2837_FSEL_ALT5 << BCM2837_FSEL_OFFS(14));
	i &= ~(BCM2837_FSEL_MASK(15));
	i |= (BCM2837_FSEL_ALT5 << BCM2837_FSEL_OFFS(15));

	BCM2837_PUT32(BCM2837_FSEL_REG(14), i);

	BCM2837_PUT32(BCM2837_GPPUD_V, 0);

	// Barrier before AP spinning for 150 cycles
	__builtin_arm_isb(ISB_SY);

	for (i = 0; i < 150; i++) {
		asm volatile ("add x0, x0, xzr");
	}

	__builtin_arm_isb(ISB_SY);

	BCM2837_PUT32(BCM2837_GPPUDCLK0_V, (1 << 14) | (1 << 15));

	__builtin_arm_isb(ISB_SY);

	for (i = 0; i < 150; i++) {
		asm volatile ("add x0, x0, xzr");
	}

	__builtin_arm_isb(ISB_SY);

	BCM2837_PUT32(BCM2837_GPPUDCLK0_V, 0);

	BCM2837_PUT32(BCM2837_AUX_MU_CNTL_REG_V, 3);
}

SECURITY_READ_ONLY_LATE(static struct pe_serial_functions) pi3_uart_serial_functions =
{
	.init = pi3_uart_init,
	.transmit_ready = pi3_uart_tr0,
	.transmit_data = pi3_uart_td0,
	.receive_ready = pi3_uart_rr0,
	.receive_data = pi3_uart_rd0,
	.device = SERIAL_PI3_UART
};

#endif /* PI3_UART */

/*****************************************************************************/

#ifdef VMAPPLE_UART

static vm_offset_t vmapple_uart0_base_vaddr = 0;

#define PL011_LCR_WORD_LENGTH_8  0x60u
#define PL011_LCR_FIFO_DISABLE   0x00u

#define PL011_LCR_FIFO_ENABLE    0x10u

#define PL011_LCR_ONE_STOP_BIT   0x00u
#define PL011_LCR_PARITY_DISABLE 0x00u
#define PL011_LCR_BREAK_DISABLE  0x00u
#define PL011_IBRD_DIV_38400     0x27u
#define PL011_FBRD_DIV_38400     0x09u
#define PL011_ICR_CLR_ALL_IRQS   0x07ffu
#define PL011_CR_UART_ENABLE     0x01u
#define PL011_CR_TX_ENABLE       0x100u
#define PL011_CR_RX_ENABLE       0x200u

#define VMAPPLE_UART0_DR         *((volatile uint32_t *) (vmapple_uart0_base_vaddr + 0x00))
#define VMAPPLE_UART0_ECR        *((volatile uint32_t *) (vmapple_uart0_base_vaddr + 0x04))
#define VMAPPLE_UART0_FR         *((volatile uint32_t *) (vmapple_uart0_base_vaddr + 0x18))
#define VMAPPLE_UART0_IBRD       *((volatile uint32_t *) (vmapple_uart0_base_vaddr + 0x24))
#define VMAPPLE_UART0_FBRD       *((volatile uint32_t *) (vmapple_uart0_base_vaddr + 0x28))
#define VMAPPLE_UART0_LCR_H      *((volatile uint32_t *) (vmapple_uart0_base_vaddr + 0x2c))
#define VMAPPLE_UART0_CR         *((volatile uint32_t *) (vmapple_uart0_base_vaddr + 0x30))
#define VMAPPLE_UART0_TIMSC      *((volatile uint32_t *) (vmapple_uart0_base_vaddr + 0x38))
#define VMAPPLE_UART0_ICR        *((volatile uint32_t *) (vmapple_uart0_base_vaddr + 0x44))

static unsigned int
vmapple_uart_transmit_ready(void)
{
	return (unsigned int) !(VMAPPLE_UART0_FR & 0x20);
}

static void
vmapple_uart_transmit_data(uint8_t c)
{
	VMAPPLE_UART0_DR = (uint32_t) c;
}

static unsigned int
vmapple_uart_receive_ready(void)
{
	return (unsigned int) !(VMAPPLE_UART0_FR & 0x10);
}

static uint8_t
vmapple_uart_receive_data(void)
{
	return (uint8_t) (VMAPPLE_UART0_DR & 0xff);
}

static void
vmapple_uart_init(void)
{
	VMAPPLE_UART0_CR = 0x0;
	VMAPPLE_UART0_ECR = 0x0;
	VMAPPLE_UART0_LCR_H = (
		PL011_LCR_WORD_LENGTH_8 |
		PL011_LCR_FIFO_ENABLE |
		PL011_LCR_ONE_STOP_BIT |
		PL011_LCR_PARITY_DISABLE |
		PL011_LCR_BREAK_DISABLE
		);
	VMAPPLE_UART0_IBRD = PL011_IBRD_DIV_38400;
	VMAPPLE_UART0_FBRD = PL011_FBRD_DIV_38400;
	VMAPPLE_UART0_TIMSC = 0x0;
	VMAPPLE_UART0_ICR = PL011_ICR_CLR_ALL_IRQS;
	VMAPPLE_UART0_CR = (
		PL011_CR_UART_ENABLE |
		PL011_CR_TX_ENABLE |
		PL011_CR_RX_ENABLE
		);
}

SECURITY_READ_ONLY_LATE(static struct pe_serial_functions) vmapple_uart_serial_functions =
{
	.init = vmapple_uart_init,
	.transmit_ready = vmapple_uart_transmit_ready,
	.transmit_data = vmapple_uart_transmit_data,
	.receive_ready = vmapple_uart_receive_ready,
	.receive_data = vmapple_uart_receive_data,
	.device = SERIAL_VMAPPLE_UART
};

#endif /* VMAPPLE_UART */

/*****************************************************************************/

/**
 * Output @str onto every registered serial interface by polling.
 *
 * @param str The stringto output.
 */
static void uart_sends_force_poll(
	const char *str
	);

static void
register_serial_functions(struct pe_serial_functions *fns)
{
	fns->next = gPESF;
	gPESF = fns;
}

/*****************************************************************************/

/*
 * sweet: framebuffer "serial" for boards with no usable UART (the Redmi Note
 * 10 Pro's debug UART engine runs in SPI mode). kprintf output is drawn onto
 * the boot framebuffer described by the ADT node "sweet-fbcon":
 *   reg    = <phys size>       absolute physical address, not arm-io relative
 *   width, height              pixels
 *   stride                     bytes per line, 32bpp
 * Lines wrap back to the top instead of scrolling; the line after the cursor
 * is kept blank so the newest output is easy to find.
 */

extern unsigned char iso_font[256 * 16];

#define FBCON_SCALE     2
#define FBCON_FG        0xffffffffu
#define FBCON_BG        0xff000000u

static volatile uint32_t *fbcon_base;
static uint32_t fbcon_width, fbcon_height, fbcon_stride;
static uint32_t fbcon_cols, fbcon_rows, fbcon_col, fbcon_row;

static void
fbcon_clear_row(uint32_t row)
{
	for (uint32_t y = row * 16 * FBCON_SCALE; y < (row + 1) * 16 * FBCON_SCALE; y++) {
		volatile uint32_t *line = fbcon_base + y * (fbcon_stride / 4);
		for (uint32_t x = 0; x < fbcon_width; x++) {
			line[x] = FBCON_BG;
		}
	}
}

static void
fbcon_newline(void)
{
	fbcon_col = 0;
	fbcon_row = (fbcon_row + 1) % fbcon_rows;
	fbcon_clear_row(fbcon_row);
	fbcon_clear_row((fbcon_row + 1) % fbcon_rows);
}

#if defined(ARM64_BOARD_CONFIG_M30LTE)
/*
 * M30LTE console -> ramoops pmsg mirror.
 *
 * Verified on-device layout (Linux 4.4.177) and upstream v6.1:
 *   ramoops 0x92400000/0x8000; dmesg zone 0x4000, pmsg zone 0x92404000/0x4000; ecc=0/0
 *   struct persistent_ram_buffer { u32 sig; atomic_t start; atomic_t size; u8 data[]; }
 *   => 12-byte header, data[] follows.
 *
 * Zone signature: persistent_ram_post_init() computes PERSISTENT_RAM_SIG ^ sig_arg.
 * ramoops passes sig_arg = 0 for the PMSG zone in BOTH Linux 4.4
 * (ramoops_init_prz(..., "pmsg", ..., 0)) and v6.1, so the real header sig is
 * 0x43474244 ^ 0 = 0x43474244. PSTORE_TYPE_PMSG (7) is the pstore FRONTEND type,
 * not the zone sig argument; using 0x43474243 would reject the real zone.
 *
 * pmsg record framing: [0]=0x6c [1]=len(u8) [2..18]=metadata [19..]=tag\0message\0
 */
#define M30_PMSG_PA      0x92404000ULL
#define M30_PMSG_SZ      0x4000u
#define M30_PMSG_SIG     0x43474244u   /* PERSISTENT_RAM_SIG ^ PMSG zone sig arg 0 */
#define M30_PMSG_HDR     12u
#define M30_REC_HDR      19u
#define M30_REC_MAGIC    0x6cu

static volatile uint8_t *m30_pmsg_base;   /* points at data[] (pa+12) */
static uint32_t m30_pmsg_cap;             /* zone size - 12 */
static uint32_t m30_line_len;
static uint8_t  m30_line[230];            /* <= 255 - 19 - tag - NUL */

static void
m30_pmsg_init(void)
{
	vm_offset_t va = ml_io_map(M30_PMSG_PA, M30_PMSG_SZ);
	volatile uint32_t *h;
	if (va == 0) {
		return;
	}
	h = (volatile uint32_t *)va;
	m30_pmsg_cap = M30_PMSG_SZ - M30_PMSG_HDR;
	if (h[0] == M30_PMSG_SIG) {
		/* Same validity rule as Linux: size <= data capacity, start <= size.
		 * If the counters violate it, Linux persistent_ram refuses the
		 * zone and /sys/fs/pstore exposes NOTHING (observed v67 in TWRP:
		 * mounted pstore, no pmsg-ramoops-0). A valid signature with an
		 * impossible cursor is stale garbage, not usable history: reset
		 * the cursors so the zone stays usable. Old data is unreadable
		 * to Linux anyway under those counters. */
		if (h[2] > m30_pmsg_cap || h[1] > m30_pmsg_cap || h[1] > h[2]) {
			h[1] = 0;
			h[2] = 0;
		}
	} else if (h[0] == 0 && h[1] == 0 && h[2] == 0) {
		/* Fresh/uninitialised zone: adopt it with the verified PMSG sig. */
		h[0] = M30_PMSG_SIG;
	} else {
		/* Wrong zone type or corrupt header: never touch it. */
		return;
	}
	m30_pmsg_base = (volatile uint8_t *)va + M30_PMSG_HDR;
}

/* Append one framed pmsg record. Non-blocking, no allocation. */
void
m30_pmsg_emit(const uint8_t *msg, uint32_t len)
{
	static const char tag[] = "XNU";
	const uint32_t taglen = 3;   /* "XNU" */
	uint32_t reclen = M30_REC_HDR + taglen + 1 + len + 1;
	volatile uint32_t *h = (volatile uint32_t *)(m30_pmsg_base - M30_PMSG_HDR);
	uint32_t start, size, i;
	volatile uint8_t *d = m30_pmsg_base;

	if (m30_pmsg_base == NULL || len == 0 || reclen > 255 ||
	    reclen > m30_pmsg_cap) {
		return;
	}
	start = h[1];   /* old start (write position) */
	size  = h[2];   /* old size  */
	/* Keep the Linux-visible invariant (start <= size <= cap) even if a
	 * previous writer left a torn header: a violating header makes the
	 * whole zone disappear from pstore. */
	if (start > m30_pmsg_cap || size > m30_pmsg_cap || start > size) {
		start = 0;
		size = 0;
	}
	if (size < m30_pmsg_cap) {
		size += reclen;
		if (size > m30_pmsg_cap) size = m30_pmsg_cap;
	}
	/* write bytes at old start, wrapping within data[] */
	i = 0;
#define PUT(b) do { d[(start + i) % m30_pmsg_cap] = (uint8_t)(b); i++; } while (0)
	PUT(M30_REC_MAGIC);
	PUT(reclen);
	for (uint32_t k = 0; k < 17; k++) PUT(0);   /* metadata: zero */
	for (uint32_t k = 0; k < taglen; k++) PUT(tag[k]);
	PUT(0);
	for (uint32_t k = 0; k < len; k++) PUT(msg[k]);
	PUT(0);
#undef PUT
	h[2] = size;
	h[1] = (start + i) % m30_pmsg_cap;
}

/* Accumulate one console line; emit on newline. Called for EVERY char,
 * including '\r' and '\n', before fbcon_transmit_data's early returns. */
static void
m30_console_char(uint8_t c)
{
	if (m30_pmsg_base == NULL) return;
	if (c == '\n') {
		if (m30_line_len) {
			m30_pmsg_emit(m30_line, m30_line_len);
			m30_line_len = 0;
		}
		return;
	}
	if (c == '\r') return;
	if (m30_line_len < sizeof(m30_line) - 1) {
		m30_line[m30_line_len++] = c;
	}
}

#if defined(ARM64_BOARD_CONFIG_M30LTE)
static uint32_t m30_ck_seq;
static void
m30_ck_emit(char phase, uint32_t dev)
{
	char buf[24];
	static const char hex[] = "0123456789abcdef";
	uint32_t seq;
	if (m30_pmsg_base == NULL) return;
	seq = m30_ck_seq;
	if (seq >= 128) return;
	m30_ck_seq = seq + 1;
	buf[0]='C'; buf[1]='K'; buf[2]=' '; buf[3]='p'; buf[4]='='; buf[5]=phase;
	buf[6]=' '; buf[7]='d'; buf[8]='='; buf[9]=hex[dev & 0xf];
	buf[10]=' '; buf[11]='s'; buf[12]='=';
	buf[13]=hex[(seq>>12)&0xf]; buf[14]=hex[(seq>>8)&0xf];
	buf[15]=hex[(seq>>4)&0xf]; buf[16]=hex[seq&0xf];
	m30_pmsg_emit(buf, 17);
}
#endif

/* Diagnostic: capture a bounded userland stderr write to the same pmsg ring.
 * Read-only copy, no security state change. Limited by the caller. */
void
m30_stderr_capture(const char *tag, const uint8_t *buf, int len)
{
	uint8_t line[190];
	int n = 0;
	static uint32_t m30_stderr_objc_suppressed;

	if (m30_pmsg_base == NULL || len <= 0) {
		return;
	}
	/* Suppress objc duplicate-class spam that floods the 16KB pmsg ring and
	 * destroys lifecycle evidence. Bounded summary every 256 drops. */
	{
		int has_class = 0, has_both = 0;
		for (int i = 0; i + 5 < len; i++) {
			if (!has_class && buf[i]=='C' && buf[i+1]=='l' && buf[i+2]=='a' && buf[i+3]=='s' && buf[i+4]=='s' && buf[i+5]==' ') has_class = 1;
			if (has_class && i + 20 < len && buf[i]=='i' && buf[i+1]=='s' && buf[i+2]==' ' && buf[i+3]=='i' && buf[i+4]=='m' && buf[i+5]=='p' && buf[i+6]=='l' && buf[i+7]=='e' && buf[i+8]=='m' && buf[i+9]=='e' && buf[i+10]=='n' && buf[i+11]=='t' && buf[i+12]=='e' && buf[i+13]=='d' && buf[i+14]==' ' && buf[i+15]=='i' && buf[i+16]=='n' && buf[i+17]==' ' && buf[i+18]=='b' && buf[i+19]=='o' && buf[i+20]=='t' && buf[i+21]=='h') { has_both = 1; break; }
		}
		if (has_class && has_both) {
			m30_stderr_objc_suppressed++;
			if ((m30_stderr_objc_suppressed % 256) == 1) {
				static const uint8_t msg[] = "DIAG objc-dup suppressed";
				m30_pmsg_emit(msg, sizeof(msg)-1);
			}
			return;
		}
	}
	while (*tag != '\0' && n < (int)sizeof(line)) {
		line[n++] = (uint8_t)*tag++;
	}
	if (n < (int)sizeof(line)) {
		line[n++] = (uint8_t)' ';
	}
	for (int i = 0; i < len && n < (int)sizeof(line); i++) {
		line[n++] = buf[i];
	}
	m30_pmsg_emit(line, (uint32_t)n);
}
#endif /* ARM64_BOARD_CONFIG_M30LTE */

static void
fbcon_init(void)
{
	fbcon_cols = fbcon_width / (8 * FBCON_SCALE);
	fbcon_rows = fbcon_height / (16 * FBCON_SCALE);
	fbcon_col = fbcon_row = 0;
	for (uint32_t r = 0; r < fbcon_rows; r++) {
		fbcon_clear_row(r);
	}
}

static unsigned int
fbcon_transmit_ready(void)
{
	return 1;
}

static void
fbcon_transmit_data(uint8_t c)
{
#if defined(ARM64_BOARD_CONFIG_M30LTE)
	/* Must run before the \r/\n early returns below, otherwise the
	 * line-flushing newline is never seen by the mirror. */
	m30_console_char(c);
#endif
	if (c == '\r') {
		fbcon_col = 0;
		return;
	}
	if (c == '\n') {
		fbcon_newline();
		return;
	}
	if (fbcon_col >= fbcon_cols) {
		fbcon_newline();
	}
	const unsigned char *glyph = iso_font + c * 16;
	uint32_t x0 = fbcon_col * 8 * FBCON_SCALE, y0 = fbcon_row * 16 * FBCON_SCALE;
	for (uint32_t gy = 0; gy < 16; gy++) {
		for (uint32_t sy = 0; sy < FBCON_SCALE; sy++) {
			volatile uint32_t *line = fbcon_base + (y0 + gy * FBCON_SCALE + sy) * (fbcon_stride / 4) + x0;
			for (uint32_t gx = 0; gx < 8; gx++) {
				uint32_t px = (glyph[gy] & (1u << gx)) ? FBCON_FG : FBCON_BG;
				for (uint32_t sx = 0; sx < FBCON_SCALE; sx++) {
					line[gx * FBCON_SCALE + sx] = px;
				}
			}
		}
	}
	fbcon_col++;
}

static unsigned int
fbcon_receive_ready(void)
{
	return 0;
}

static uint8_t
fbcon_receive_data(void)
{
	return 0;
}

SECURITY_READ_ONLY_LATE(static struct pe_serial_functions) sweet_fbcon_serial_functions =
{
	.init = fbcon_init,
	.transmit_ready = fbcon_transmit_ready,
	.transmit_data = fbcon_transmit_data,
	.receive_ready = fbcon_receive_ready,
	.receive_data = fbcon_receive_data,
	.device = SERIAL_SWEET_FBCON
};

static void
fbcon_probe(void)
{
	DTEntry entry;
	uint64_t const *reg;
	uint32_t const *val;
	unsigned int size;

	#if defined(ARM64_BOARD_CONFIG_M30LTE)
	if (SecureDTFindEntry("name", M30LTE_FBCON_NODE_NAME, &entry) != kSuccess ||
	#elif defined(A5XELTE)
	if (SecureDTFindEntry("name", "a5xelte-fbcon", &entry) != kSuccess ||
	#else
	if (SecureDTFindEntry("name", "sweet-fbcon", &entry) != kSuccess ||
	#endif
	    SecureDTGetProperty(entry, "reg", (void const **)&reg, &size) != kSuccess || size < 16) {
		return;
	}
	if (SecureDTGetProperty(entry, "width", (void const **)&val, &size) == kSuccess) {
		fbcon_width = *val;
	}
	if (SecureDTGetProperty(entry, "height", (void const **)&val, &size) == kSuccess) {
		fbcon_height = *val;
	}
	if (SecureDTGetProperty(entry, "stride", (void const **)&val, &size) == kSuccess) {
		fbcon_stride = *val;
	}
	if (!fbcon_width || !fbcon_height || fbcon_stride < fbcon_width * 4) {
		return;
	}
	sweet_early_mark(17, "fbcon config read; mapping");
	fbcon_base = (volatile uint32_t *)ml_io_map_wcomb(reg[0], reg[1]);
	sweet_early_mark(18, "fbcon mapping returned");
	if (fbcon_base != NULL) {
#if defined(ARM64_BOARD_CONFIG_M30LTE)
		m30_pmsg_init();
#endif
		register_serial_functions(&sweet_fbcon_serial_functions);
	}
}

#if HIBERNATION
/**
 * Transitions the serial driver into a mode that can be run in the hibernation
 * resume context. In this mode, the serial driver runs at a barebones level
 * without making sure the serial devices are properly initialized or utilizing
 * features such as the software drain timer for dockchannels.
 *
 * Upon the next call to serial_init (once the hibernation image has been
 * loaded), this mode is exited and we return to the normal operation of the
 * driver.
 */
MARK_AS_HIBERNATE_TEXT void
serial_hibernation_init(void)
{
	uart_hibernation = true;
#if defined(APPLE_UART)
	apple_uart_registers = (apple_uart_registers_t *)gHibernateGlobals.hibUartRegPhysBase;
#endif /* defined(APPLE_UART) */
#if defined(DOCKCHANNEL_UART)
	dockchannel_uart_base = gHibernateGlobals.dockChannelRegPhysBase;
#endif /* defined(DOCKCHANNEL_UART) */
}

/**
 * Transitions the serial driver back to non-hibernation mode so it can resume
 * normal operations. Should only be called from serial_init on a hibernation
 * resume.
 */
MARK_AS_HIBERNATE_TEXT static void
serial_hibernation_cleanup(void)
{
	uart_hibernation = false;
#if defined(APPLE_UART)
	apple_uart_registers = (apple_uart_registers_t *)gHibernateGlobals.hibUartRegVirtBase;
#endif /* defined(APPLE_UART) */
#if defined(DOCKCHANNEL_UART)
	dockchannel_uart_base = gHibernateGlobals.dockChannelRegVirtBase;
#endif /* defined(DOCKCHANNEL_UART) */
}
#endif /* HIBERNATION */

int
serial_init(void)
{
	DTEntry         entryP = NULL;
	uint32_t        prop_size;
	vm_offset_t     soc_base;
	uintptr_t const *reg_prop;
	uint32_t const  *prop_value __unused = NULL;

	struct pe_serial_functions *fns = gPESF;

	/**
	 * Even if the serial devices have already been initialized on cold boot,
	 * when coming out of a sleep/wake, they'll need to be re-initialized. Since
	 * the uart_initted value is kept across a sleep/wake, always re-initialize
	 * to be safe.
	 */
	if (uart_initted) {
#if HIBERNATION
		if (uart_hibernation) {
			serial_hibernation_cleanup();
		}
#endif /* HIBERNATION */
		while (fns != NULL) {
			fns->init();
			fns = fns->next;
		}

		return 1;
	}

	soc_base = pe_arm_get_soc_base_phys();

	if (soc_base == 0) {
		return 0;
	}

	PE_parse_boot_argn("disable-uart-irq", &disable_uart_irq, sizeof(disable_uart_irq));

	fbcon_probe();

#ifdef PI3_UART
	if (SecureDTFindEntry("name", "gpio", &entryP) == kSuccess) {
		SecureDTGetProperty(entryP, "reg", (void const **)&reg_prop, &prop_size);
		pi3_gpio_base_vaddr = ml_io_map(soc_base + *reg_prop, *(reg_prop + 1));
	}
	if (SecureDTFindEntry("name", "aux", &entryP) == kSuccess) {
		SecureDTGetProperty(entryP, "reg", (void const **)&reg_prop, &prop_size);
		pi3_aux_base_vaddr = ml_io_map(soc_base + *reg_prop, *(reg_prop + 1));
	}
	if ((pi3_gpio_base_vaddr != 0) && (pi3_aux_base_vaddr != 0)) {
		register_serial_functions(&pi3_uart_serial_functions);
	}
#endif /* PI3_UART */

#ifdef VMAPPLE_UART
	if (SecureDTFindEntry("name", "uart0", &entryP) == kSuccess) {
		SecureDTGetProperty(entryP, "reg", (void const **)&reg_prop, &prop_size);
		vmapple_uart0_base_vaddr = ml_io_map(soc_base + *reg_prop, *(reg_prop + 1));
	}

	if (vmapple_uart0_base_vaddr != 0) {
		register_serial_functions(&vmapple_uart_serial_functions);
	}
#endif /* VMAPPLE_UART */

#ifdef DOCKCHANNEL_UART
	uint32_t no_dockchannel_uart = 0;
	if (SecureDTFindEntry("name", "dockchannel-uart", &entryP) == kSuccess) {
		SecureDTGetProperty(entryP, "reg", (void const **)&reg_prop, &prop_size);
		// Should be two reg entries
		if (prop_size / sizeof(uintptr_t) != 4) {
			panic("Malformed dockchannel-uart property");
		}
		dockchannel_uart_base = ml_io_map(soc_base + *reg_prop, *(reg_prop + 1));
		dock_agent_base = ml_io_map(soc_base + *(reg_prop + 2), *(reg_prop + 3));
		PE_parse_boot_argn("no-dockfifo-uart", &no_dockchannel_uart, sizeof(no_dockchannel_uart));
		// Keep the old name for boot-arg
		if (no_dockchannel_uart == 0) {
			register_serial_functions(&dockchannel_serial_functions);
			SecureDTGetProperty(entryP, "max-aop-clk", (void const **)&prop_value, &prop_size);
			max_dockchannel_drain_period = (uint32_t)((prop_value)?  (*prop_value * 0.03) : DOCKCHANNEL_DRAIN_PERIOD);
			prop_value = NULL;
			SecureDTGetProperty(entryP, "enable-sw-drain", (void const **)&prop_value, &prop_size);
			use_sw_drain = (prop_value)?  *prop_value : 0;
			prop_value = NULL;
			SecureDTGetProperty(entryP, "dock-wstat-mask", (void const **)&prop_value, &prop_size);
			dock_wstat_mask = (prop_value)?  *prop_value : 0x1ff;
			prop_value = NULL;
			SecureDTGetProperty(entryP, "interrupts", (void const **)&prop_value, &prop_size);
			if (prop_value) {
				dockchannel_serial_functions.has_irq = true;
			}

			/* Set sane defaults for dockchannel globals. */
			prev_dockchannel_spaces = rDOCKCHANNELS_DEV_WSTAT(DOCKCHANNEL_UART_CHANNEL) & dock_wstat_mask;
			dockchannel_drain_deadline = mach_absolute_time() + dockchannel_stall_grace;
		} else {
			dockchannel_clear_intr();
		}
		// If no dockchannel-uart is found in the device tree, fall back
		// to looking for the traditional UART serial console.
	}

#endif /* DOCKCHANNEL_UART */

#ifdef APPLE_UART
	char const *serial_compat = 0;
	uint32_t use_legacy_uart = 0;

	/* Check if we should enable this deprecated serial device. */
	PE_parse_boot_argn("use-legacy-uart", &use_legacy_uart, sizeof(use_legacy_uart));

	/*
	 * The boot serial port should have a property named "boot-console".
	 * If we don't find it there, look for "uart0" and "uart1".
	 */
	if (SecureDTFindEntry("boot-console", NULL, &entryP) == kSuccess) {
		SecureDTGetProperty(entryP, "reg", (void const **)&reg_prop, &prop_size);
		apple_uart_registers = (apple_uart_registers_t *)ml_io_map(soc_base + *reg_prop, *(reg_prop + 1));
		SecureDTGetProperty(entryP, "compatible", (void const **)&serial_compat, &prop_size);
	} else if (SecureDTFindEntry("name", "uart0", &entryP) == kSuccess) {
		SecureDTGetProperty(entryP, "reg", (void const **)&reg_prop, &prop_size);
		apple_uart_registers = (apple_uart_registers_t *)ml_io_map(soc_base + *reg_prop, *(reg_prop + 1));
		SecureDTGetProperty(entryP, "compatible", (void const **)&serial_compat, &prop_size);
	} else if (SecureDTFindEntry("name", "uart1", &entryP) == kSuccess) {
		SecureDTGetProperty(entryP, "reg", (void const **)&reg_prop, &prop_size);
		apple_uart_registers = (apple_uart_registers_t *)ml_io_map(soc_base + *reg_prop, *(reg_prop + 1));
		SecureDTGetProperty(entryP, "compatible", (void const **)&serial_compat, &prop_size);
	}

	if (NULL != entryP) {
		prop_value = NULL;
		SecureDTGetProperty(entryP, "sampling", (void const **)&prop_value, &prop_size);
		if (prop_value) {
			dt_sampling = *prop_value;
		}

		prop_value = NULL;
		SecureDTGetProperty(entryP, "ubrdiv", (void const **)&prop_value, &prop_size);
		if (prop_value) {
			dt_ubrdiv = *prop_value;
		}

		SecureDTGetProperty(entryP, "interrupts", (void const **)&prop_value, &prop_size);
		if (prop_value) {
			apple_serial_functions.has_irq = true;
		}

		/* Workaround to enable legacy serial for fastsim targets until clients migrate to dockchannels. */
		SecureDTGetProperty(entryP, "enable-legacy-serial", (void const **)&prop_value, &prop_size);
		if (prop_value) {
			use_legacy_uart = 1;
		}
	}

	if (use_legacy_uart && serial_compat && !strcmp(serial_compat, "uart-1,samsung")) {
#if defined(ARM64_BOARD_CONFIG_M30LTE)
		/*
		 * M30LTE uses fbcon+pmsg for console. The Samsung/apple UART MMIO
		 * (ufstat/enable_irq) is not proven safe here: 0460/0462b pstore
		 * showed console-before IOLog hung before return, and uart_putc_options_
		 * probes apple_uart first (prepended) then fbcon. Skipping registration
		 * avoids any UART MMIO probe on M30LTE; fbcon remains registered.
		 */
		(void)0;
#else
		register_serial_functions(&apple_serial_functions);
#endif
	}
#endif /* APPLE_UART */

	if (gPESF == NULL) {
		return 0;
	}

	fns = gPESF;
	while (fns != NULL) {
		serial_do_transmit = 1;
		fns->init();
		if (fns->has_irq) {
			serial_irq_status |= fns->device; // serial_device_t is one-hot
		}
		fns = fns->next;
	}

#if HIBERNATION
	/* hibernation needs to know the UART register addresses since it can't directly use this serial driver */
	if (dockchannel_uart_base) {
		gHibernateGlobals.dockChannelRegPhysBase = ml_vtophys(dockchannel_uart_base);
		gHibernateGlobals.dockChannelRegVirtBase = dockchannel_uart_base;
		gHibernateGlobals.dockChannelWstatMask = dock_wstat_mask;
	}
	if (apple_uart_registers) {
		gHibernateGlobals.hibUartRegPhysBase = ml_vtophys((vm_offset_t)apple_uart_registers);
		gHibernateGlobals.hibUartRegVirtBase = (vm_offset_t)apple_uart_registers;
	}
#endif /* HIBERNATION */

	/* Complete. */
	uart_initted = true;
	return 1;
}

/**
 * Forbid or allow transmission over each serial until they receive data.
 */
void
serial_set_on_demand(bool on_demand)
{
	/* Enable or disable transmission. */
	serial_do_transmit = !on_demand;

	/* If on-demand is enabled, report it. */
	if (on_demand) {
		uart_sends_force_poll(
			"On-demand serial mode selected.\n"
			"Waiting for user input to send logs.\n"
			);
	}
}

/**
 * Returns a deadline for the longest time the serial driver should wait for an
 * interrupt for. This serves as a timeout for the IRQ to allow for the software
 * drain timer that dockchannels supports.
 *
 * @param fns serial functions representing the device to find the deadline for
 *
 * @returns absolutetime deadline for this device's IRQ.
 */
static uint64_t
serial_interrupt_deadline(__unused struct pe_serial_functions *fns)
{
#if defined(DOCKCHANNEL_UART)
	if (fns->device == SERIAL_DOCKCHANNEL && use_sw_drain) {
		return dockchannel_drain_deadline;
	}
#endif

	/**
	 *  Default to 1.5ms for all other devices. 1.5ms was chosen as the baudrate
	 * of the AppleSerialDevice is 115200, meaning that it should only take
	 * ~1.5ms to drain the 16 character buffer completely.
	 */
	uint64_t timeout_interval;
	nanoseconds_to_absolutetime(1500 * NSEC_PER_USEC, &timeout_interval);
	return mach_absolute_time() + timeout_interval;
}

/**
 * Goes to sleep waiting for an interrupt from a specificed serial device.
 *
 * @param fns serial functions representing the device to wait for
 */
static void
serial_wait_for_interrupt(struct pe_serial_functions *fns)
{
	assert_wait_deadline(fns, THREAD_UNINT, serial_interrupt_deadline(fns));
	if (!fns->transmit_ready()) {
		fns->enable_irq();
		thread_block(THREAD_CONTINUE_NULL);
	} else {
		clear_wait(current_thread(), THREAD_AWAKENED);
	}
}

/**
 * Output a character onto every registered serial interface.
 *
 * @param c The character to output.
 * @param poll Whether the driver should poll to send the character or if it can
 *             wait for an interrupt.
 * @param force : send even if transmission is disabled on the serial.
 */
MARK_AS_HIBERNATE_TEXT void
static
uart_putc_options_(char c, bool poll, bool force)
{
	struct pe_serial_functions *fns = gPESF;

	while (fns != NULL) {
		if (force || serial_do_transmit) {
			uint64_t deadline = 0;
			bool have_deadline = false;
			for (;;) {
#if defined(ARM64_BOARD_CONFIG_M30LTE)
				m30_ck_emit('B', (uint32_t)fns->device);
#endif
				unsigned int ready = fns->transmit_ready();
#if defined(ARM64_BOARD_CONFIG_M30LTE)
				m30_ck_emit('A', (uint32_t)fns->device);
#endif
				if (ready) {
					break;
				}
				if (!have_deadline) {
					uint64_t interval = 0;
					nanoseconds_to_absolutetime(5000ULL * NSEC_PER_USEC, &interval);
					deadline = mach_absolute_time() + interval;
					have_deadline = true;
				}
				if (mach_absolute_time() >= deadline) {
					/*
					 * Safety bound: a wedged/unclocked UART must not hang
					 * the kernel (observed M30 present() stuck in IOLog
					 * _cnputc when TX FIFO never drained). Drop this char
					 * on this device; other devices (e.g. fbcon/pstore path
					 * already appended) are unaffected.
					 */
					goto next_fns;
				}
				if (!uart_hibernation) {
					if (!poll && irq_available_and_ready(fns)) {
#if defined(ARM64_BOARD_CONFIG_M30LTE)
						m30_ck_emit('E', (uint32_t)fns->device);
#endif
						serial_wait_for_interrupt(fns);
#if defined(ARM64_BOARD_CONFIG_M30LTE)
						m30_ck_emit('e', (uint32_t)fns->device);
#endif
					} else {
						serial_poll();
					}
				} else {
					/* Hibernation: no interrupt/timer wait path; do not spin. */
					goto next_fns;
				}
			}
#if defined(ARM64_BOARD_CONFIG_M30LTE)
			m30_ck_emit('T', (uint32_t)fns->device);
#endif
			fns->transmit_data((uint8_t)c);
#if defined(ARM64_BOARD_CONFIG_M30LTE)
			m30_ck_emit('t', (uint32_t)fns->device);
#endif
		}
next_fns:
#if defined(ARM64_BOARD_CONFIG_M30LTE)
		m30_ck_emit('N', (uint32_t)fns->device);
#endif
		fns = fns->next;
	}
}

/**
 * Output a character onto every registered serial interface whose
 * transmission is enabled..
 *
 * @param c The character to output.
 * @param poll Whether the driver should poll to send the character or if it can
 *             wait for an interrupt
 */
MARK_AS_HIBERNATE_TEXT void
uart_putc_options(char c, bool poll)
{
	uart_putc_options_(c, poll, 0);
}

/**
 * Output a character onto every registered serial interface whose
 * transmission is enabled by polling.
 *
 * @param c The character to output.
 */
void
uart_putc(char c)
{
	uart_putc_options(c, true);
}

/**
 * Output @str onto every registered serial interface by polling.
 *
 * @param str The stringto output.
 */
static void
uart_sends_force_poll(
	const char *str)
{
	char c;
	while ((c = *(str++))) {
		uart_putc_options_(c, true, true);
	}
}

/**
 * Read a character from the first registered serial interface that has data
 * available.
 *
 * @return The character if any interfaces have data available, otherwise -1.
 */
int
uart_getc(void)
{
	struct pe_serial_functions *fns = gPESF;
	while (fns != NULL) {
		if (fns->receive_ready()) {
			serial_do_transmit = 1;
			return (int)fns->receive_data();
		}
		fns = fns->next;
	}
	return -1;
}

/**
 * Enables IRQs for a specific serial device and returns whether or not IRQs for
 * that device where enabled successfully. For a serial driver to have irqs
 * enabled, it must have the enable_irq, disable_irq, and acknowledge_irq
 * functions defined and the has_irq flag set.
 *
 * @param device Serial device to enable irqs on
 * @note This function should only be called from the AppleSerialShim kext
 */
kern_return_t
serial_irq_enable(serial_device_t device)
{
	struct pe_serial_functions *fns = get_serial_functions(device);

	if (!fns || !fns->has_irq || disable_uart_irq) {
		return KERN_FAILURE;
	}

	serial_irq_status &= ~device;

	return KERN_SUCCESS;
}

/**
 * Performs any actions needed to handle this IRQ. Wakes up the thread waiting
 * on the interrupt if one exists.
 *
 * @param device Serial device that generated the IRQ.
 * @note Interrupts will have already been cleared and disabled by serial_irq_filter.
 * @note This function should only be called from the AppleSerialShim kext.
 */
kern_return_t
serial_irq_action(serial_device_t device)
{
	struct pe_serial_functions *fns = get_serial_functions(device);

	if (!fns || !fns->has_irq) {
		return KERN_FAILURE;
	}

	/**
	 * Because IRQs are enabled only when we know a thread is about to sleep, we
	 * can call wake up and reasonably expect there to be a thread waiting.
	 */
	thread_wakeup(fns);

	return KERN_SUCCESS;
}

/**
 * Returns true if the pending IRQ for device is one that can be handled by the
 * platform serial driver.
 *
 * @param device Serial device that generated the IRQ.
 * @note This function is called from a primary interrupt context and should be
 *       kept lightweight.
 * @note This function should only be called from the AppleSerialShim kext
 */
bool
serial_irq_filter(serial_device_t device)
{
	struct pe_serial_functions *fns = get_serial_functions(device);

	if (!fns || !fns->has_irq) {
		return false;
	}

	/**
	 * Disable IRQs until next time a thread waits for an interrupt to prevent an interrupt storm.
	 */
	const bool had_irqs_enabled = fns->disable_irq();
	const bool was_our_interrupt = fns->acknowledge_irq();

	/* Re-enable IRQs if the interrupt wasn't for us. */
	if (had_irqs_enabled && !was_our_interrupt) {
		fns->enable_irq();
	}

	return was_our_interrupt;
}

/**
 * Prepares all serial devices to go to sleep by draining the hardware FIFOs
 * and disabling interrupts.
 */
void
serial_go_to_sleep(void)
{
	struct pe_serial_functions *fns = gPESF;
	while (fns != NULL) {
		if (irq_available_and_ready(fns)) {
			fns->disable_irq();
		}
		fns = fns->next;
	}

#ifdef APPLE_UART
	/* APPLE_UART needs to drain FIFO before sleeping */
	if (get_serial_functions(SERIAL_APPLE_UART)) {
		apple_uart_drain_fifo();
	}
#endif /* APPLE_UART */
}
