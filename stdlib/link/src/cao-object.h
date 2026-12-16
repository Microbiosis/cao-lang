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
/* Runner returns nonzero on failure, including a mismatched receipt length. */
typedef int (*cao_object_frame_runner)(const void *,const uint8_t *,size_t,uint8_t *,size_t);
/* Internal loader: header scalars plus a matched set of section/symbol/relocation
 * receipts from the Cao readers. Only the independent raw-object wrapper
 * passes all receipts as null. Bounds are checked before accessing slices. */
int cao_object_parse_sections(const uint8_t *, size_t, const char *, uint64_t,
                              unsigned, unsigned, const uint8_t *, size_t, const uint8_t *, size_t,
                              const uint8_t *, size_t, cao_object_frame_runner, const void *,
                              const void *, const void *, const void *, const void *, cao_object *);
void cao_object_free(cao_object *);
#endif
