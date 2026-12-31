#ifndef CAO_WIN64_COFF_LIMITS_H
#define CAO_WIN64_COFF_LIMITS_H
/* SPDX-License-Identifier: MIT
 * CMX1/2: u32 byte length, 8-byte header, 4-byte length and at least
 * 20 payload bytes per top-level record. This arithmetic is a wire
 * representation bound, not an independent object quota. */
enum { CAO_WIN64_PACKET_COUNT_MAX=(0xffffffffu-8u)/24u };
#endif
