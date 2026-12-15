/* SPDX-License-Identifier: MIT */
#ifndef CAO_HOST_H
#define CAO_HOST_H
#include <stddef.h>
#include <stdint.h>
#define CAO_HOST_MAX_PAYLOAD (8u*1024u*1024u)
/* req is borrowed. On return, *reply is NULL or malloc-owned by caller even
   on error. Return 0 for framed status/result, nonzero for fatal host failure. */
typedef int (*cao_host_call_fn)(void *ctx, uint16_t service, uint16_t method,
    const uint8_t *req, size_t req_len, uint16_t *status,
    uint8_t **reply, size_t *reply_len);
/* Already assembled CVM2, with no trailing input; 0 success, 1 guest invalid,
   2 internal/host error. Does not mutate the input file. */
int cao_host_run_bytes(const uint8_t *data, size_t len,
    cao_host_call_fn handler, void *ctx);
int cao_host_run(const char *filename, cao_host_call_fn handler, void *ctx);
#endif
