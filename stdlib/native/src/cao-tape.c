/* Native tape and direct library bridge: no bytecode or transport. */
#include "cao-tape.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

static int error(const char *msg) {
    fprintf(stderr, "cao-tape: %s\n", msg);
    return 1;
}

static int in_tape(int64_t p) {
    return p >= -(int64_t)CAO_TAPE_SIDE_CELLS && p < (int64_t)CAO_TAPE_SIDE_CELLS;
}

/* Both allocations are zero-filled, including capacity left of the origin. */
static int grow(cao_tape *t, int32_t p) {
    uint8_t **bytes = p < 0 ? &t->left : &t->right;
    size_t *size = p < 0 ? &t->left_size : &t->right_size;
    size_t index = p < 0 ? (size_t)(-1 - p) : (size_t)p;
    if (index < *size) return 0;
    size_t next = *size ? *size : 256;
    while (next <= index) next *= 2;
    uint8_t *b = realloc(*bytes, next);
    if (!b) return error("could not grow tape");
    memset(b + *size, 0, next - *size);
    *bytes = b;
    *size = next;
    return 0;
}

static uint8_t *cell(cao_tape *t, int32_t p) {
    return p < 0 ? t->left + (-1 - p) : t->right + p;
}

int cao_tape_open(cao_tape *t) {
    if (!t) return error("missing tape");
    *t = (cao_tape){0};
#ifdef _WIN32
    int previous_in = _setmode(_fileno(stdin), _O_BINARY);
    if (previous_in == -1 || _setmode(_fileno(stdout), _O_BINARY) == -1) {
        if (previous_in != -1) (void)_setmode(_fileno(stdin), previous_in);
        return error("could not enable binary standard input and output");
    }
#endif
    return grow(t, 0);
}

void cao_tape_close(cao_tape *t) {
    if (!t) return;
    free(t->left);
    free(t->right);
    *t = (cao_tape){0};
}

int cao_tape_move(cao_tape *t, int delta) {
    int64_t p = (int64_t)t->position + delta;
    if (!in_tape(p)) return error("coordinate exceeds tape limit");
    if (grow(t, (int32_t)p)) return 1;
    t->position = (int32_t)p;
    return 0;
}

unsigned cao_tape_get(cao_tape *t) {
    return *cell(t, t->position);
}

int cao_tape_set(cao_tape *t, unsigned val) {
    *cell(t, t->position) = (uint8_t)val;
    return 0;
}

int cao_tape_read(cao_tape *t) {
    int c = fgetc(stdin);
    if (c == EOF) return ferror(stdin) ? error("standard input read failed") : 0;
    return cao_tape_set(t, (unsigned)c);
}

int cao_tape_emit(cao_tape *t, int decimal) {
    unsigned n = cao_tape_get(t);
    if (decimal) {
        uint8_t b[4];
        size_t i = 0;
        if (n >= 100) b[i++] = (uint8_t)('0' + n / 100);
        if (n >= 10) b[i++] = (uint8_t)('0' + (n / 10) % 10);
        b[i++] = (uint8_t)('0' + n % 10);
        b[i++] = '\n';
        return cao_native_emit(b, i);
    }
    uint8_t b = (uint8_t)n;
    return cao_native_emit(&b, 1);
}

int cao_tape_call(cao_tape *t, cao_native *n, const cao_tape_binding *b) {
    if (!t || !n || !b || b->argc > 32 || b->out_tag > 255)
        return error("invalid library binding");
    int32_t p = t->position;
    size_t raw = 0, request = 0;
    for (uint16_t i = 0; i < b->argc; ++i) {
        if (b->arg_tag[i] > 255)
            return error("invalid library binding argument tag");
        raw += b->arg_width[i];
        request += b->arg_width[i] + (size_t)(b->arg_tag[i] >= 0);
    }
    const size_t span = raw > b->out_width ? raw : b->out_width;
    const int64_t last = (int64_t)p + 1 + (int64_t)span;
    if (!in_tape(last)) return error("library call exceeds tape limit");
    /* Reserve everything before invoking the provider; never write a partial result. */
    if (grow(t, (int32_t)last) || (p < 0 && last >= 0 && grow(t, -1))) return 1;
    const size_t result = b->out_width;
    size_t total = request + result;
    uint8_t *mem = total ? malloc(total) : NULL;
    if (total && !mem) return error("could not allocate library buffers");
    uint8_t *out = result ? mem + request : NULL;
    size_t at = 0;
    int32_t data = p + 2;
    for (uint16_t i = 0; i < b->argc; ++i) {
        if (b->arg_tag[i] >= 0) mem[at++] = (uint8_t)b->arg_tag[i];
        for (uint16_t k = 0; k < b->arg_width[i]; ++k) mem[at++] = *cell(t, data++);
    }
    uint16_t status = 0;
    if (cao_native_try_call(n, b->package, b->service, b->method, mem,
                            request, out, result, b->out_tag < 0 ? -1 : b->out_tag, &status)) {
        free(mem);
        return error("invalid native library call");
    }
    *cell(t, p) = (uint8_t)status;
    *cell(t, p + 1) = (uint8_t)(status >> 8);
    if (!status)
        for (size_t i = 0; i < result; ++i) *cell(t, p + 2 + (int32_t)i) = out[i];
    free(mem);
    return 0;
}
