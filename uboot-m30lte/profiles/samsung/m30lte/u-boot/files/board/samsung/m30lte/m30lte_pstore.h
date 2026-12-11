/* SPDX-License-Identifier: GPL-2.0 */
#ifndef M30LTE_PSTORE_H
#define M30LTE_PSTORE_H

#ifdef __UBOOT__
#include <linux/types.h>
#else
#include <stdint.h>
#endif

/*
 * Persistent early-boot log in the device-verified ramoops region.
 *
 * The region was verified on the physical SM-M305F via TWRP:
 * /sys/module/ramoops/parameters/{mem_address=2453667840, mem_size=32768,
 * record_size=16384, pmsg_size=16384, console_size=0} (0x92400000/0x8000/
 * 0x4000). The stock DTB carries no ramoops node; the TWRP kernel hardcodes
 * the same layout. Our writer touches ONLY the single dmesg record slot at
 * region+0x4000 -- never the pmsg area at region+0.
 *
 * Record layout (kernmsg_hdr style, dual-readable):
 *   u16 total_len (little-endian, header+text+trailer)
 *   u8  version = 2
 *   char magic[7] = "Ramoops"
 *   text lines...
 *   trailer line: "[M30UBOOTLOG fnv=%08x]\n" (FNV-1a over preceding text)
 * A reader expecting the magic at offset 0 falls back to raw text and still
 * sees the log after the 10-byte prefix. Appends across warm reboots are
 * detected via the header+trailer checksum; corrupt state is overwritten.
 */

/* Pure core (host-testable): append text to the record in region[0..size).
 * region points at the dmesg slot, size is the slot size. Returns the new
 * total record length, or a negative error. Never writes outside the slot. */
long m30lte_pstore_append(void *region, unsigned long size,
			  const char *text, unsigned long len);

/* Validate/scan an existing record: returns its total length if the header
 * and trailer checksum are valid, else 0. */
unsigned long m30lte_pstore_record_len(const void *region, unsigned long size);

#ifndef __UBOOT__
/* Host test visibility for the format constants. */
#define M30LTE_PSTORE_HDR_SIZE 10UL
#endif

#ifdef __UBOOT__
/* Early (pre-relocation, called from board_early_init_f via the board
 * patch): log entry banner, CurrentEL and saved x0/DTB address. Pure
 * memory writes only -- no UART, no allocation, no dependencies. */
void m30lte_pstore_early(void);

/* Late (post-relocation): log DRAM banks, relocation address and UART
 * state; also LMB-reserves the ramoops region against payload staging. */
void m30lte_pstore_late(void);
#endif

#endif
