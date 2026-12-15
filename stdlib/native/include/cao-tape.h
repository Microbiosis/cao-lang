#ifndef CAO_TAPE_H
#define CAO_TAPE_H

#include "cao-native.h"

#ifdef __cplusplus
extern "C" {
#endif

#define CAO_TAPE_SIDE_CELLS (16u * 1024u * 1024u)

/* Use only through the API. Coordinates range from -SIDE to SIDE-1. */
typedef struct cao_tape {
    uint8_t *left, *right;
    size_t left_size, right_size;
    int32_t position;
} cao_tape;

typedef struct cao_tape_binding {
    const char *package;
    uint16_t service, method;
    uint16_t argc;
    uint16_t arg_width[32];
    int16_t arg_tag[32];
    uint16_t out_width;
    int16_t out_tag;
} cao_tape_binding;

int cao_tape_open(cao_tape *);
void cao_tape_close(cao_tape *);
int cao_tape_move(cao_tape *, int delta);
unsigned cao_tape_get(cao_tape *);
int cao_tape_set(cao_tape *, unsigned val);
int cao_tape_read(cao_tape *);
int cao_tape_emit(cao_tape *, int decimal);

/*
 * Calls leave the coordinate unchanged. Cells p and p+1 receive the
 * little-endian status. Cells p+2 onward are replaced by the result
 * only on success. Application failures return zero after storing status.
 */
int cao_tape_call(cao_tape *, cao_native *, const cao_tape_binding *);

#ifdef __cplusplus
}
#endif
#endif
