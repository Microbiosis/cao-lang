// SPDX-License-Identifier: MIT
#ifndef CAO_LINK_SOURCE_H
#define CAO_LINK_SOURCE_H

#include <stddef.h>

/* Validate Cao16 source, then emit C statements for the native tape API.
 * Both the callback and cao_source_codegen return zero on success. */
int cao_source_codegen(const char *filename, const unsigned char *src, size_t len,
                       unsigned expected_calls,
                       int (*emit)(void *, const char *, size_t), void *ctx);

/* Calls appear as C with their static index; other events are lowered Cao primitives. */
int cao_source_walk(const char *,const unsigned char *,size_t,unsigned,
                    int (*)(void *,char,unsigned),void *);

#endif
