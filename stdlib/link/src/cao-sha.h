// SPDX-License-Identifier: MIT
#ifndef CAO_SHA_H
#define CAO_SHA_H

#include <stddef.h>
#include <stdint.h>

typedef struct {
    uint32_t h[8];
    uint64_t bytes;
    size_t used;
    unsigned char block[64];
} CaoSha256;
void cao_sha256_init(CaoSha256 *s);
void cao_sha256_update(CaoSha256 *s, const void *data, size_t n);
void cao_sha256_hex(CaoSha256 *s, char out[65]);
int cao_integrity_command(int argc, char **argv);

#endif
