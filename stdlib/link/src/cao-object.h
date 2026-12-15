// SPDX-License-Identifier: MIT
#ifndef CAO_OBJECT_H
#define CAO_OBJECT_H
#include <stddef.h>
#include <stdint.h>
typedef struct {
    const uint8_t *text;
    size_t size, entry;
} cao_object;
int cao_object_parse(const uint8_t *, size_t, const char *, cao_object *);
#endif
