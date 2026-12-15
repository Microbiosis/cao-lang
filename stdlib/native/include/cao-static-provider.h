// SPDX-License-Identifier: MIT
#ifndef CAO_STATIC_PROVIDER_H
#define CAO_STATIC_PROVIDER_H
#include "cao-image.h"

/* Linux x86-64 System V, freestanding position-independent provider entry.
 * Return 0 on transport success and set *status to the provider status
 * (0 for success); nonzero return denotes backend failure. Result storage
 * is caller-owned, CAO_OBJECT_OUTPUT_MAX bytes, and *out_n starts at zero.
 * No host calls, writable globals, TLS, exceptions, or unresolved symbols.
 */
typedef int cao_static_provider_entry(uint16_t service,uint16_t method,
        const uint8_t *request,size_t request_n,uint8_t *out,size_t *out_n,
        uint16_t *status);
#endif
