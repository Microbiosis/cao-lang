// SPDX-License-Identifier: MIT
#ifndef CAO_OBJECT_H
#define CAO_OBJECT_H
#include <stddef.h>
#include <stdint.h>
typedef struct {
    uint8_t *text; /* owned, laid out and relocated for placement at a 16-byte boundary */
    size_t size, entry;
} cao_object;
int cao_object_parse(const uint8_t *, size_t, const char *, cao_object *);
void cao_object_free(cao_object *);
#endif
