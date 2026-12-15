#include "cao-tape.h"
#undef NDEBUG
#include <assert.h>
#include <stdlib.h>

static void put(cao_tape *t, int offset, unsigned value) {
    assert(!cao_tape_move(t, offset));
    assert(!cao_tape_set(t, value));
    assert(!cao_tape_move(t, -offset));
}
static unsigned at(cao_tape *t, int offset) {
    assert(!cao_tape_move(t, offset));
    unsigned i = cao_tape_get(t);
    assert(!cao_tape_move(t, -offset));
    return i;
}

static int invoke(void *ctx, uint16_t s, uint16_t m, const uint8_t *data,
                  size_t size, uint8_t **out, size_t *len, uint16_t *status) {
    unsigned *calls = ctx;
    ++*calls;
    assert(s == 50 && size == 4);
    assert(data[0] == 1 && data[1] == 0xa1 && data[2] == 0x56 && data[3] == 0x34);
    *out = malloc(3);
    assert(*out);
    *len = m == 4 ? 1 : 3;
    (*out)[0] = m == 5 ? 3 : 2;
    (*out)[1] = 0x89;
    (*out)[2] = 0xab;
    if (m == 2) *status = 0x1234;
    return m == 3 ? -1 : 0;
}

static void release(void *ctx, uint8_t *p) {
    ++*((unsigned *)ctx + 1);
    free(p);
}

int main(void) {
    cao_tape t;
    assert(!cao_tape_open(&t));
    cao_native *n = cao_native_open();
    assert(n);
    unsigned counters[2] = {0, 0};
    const cao_native_provider demo = {
        CAO_NATIVE_ABI_VERSION, "demo", "1.0.0", 50, 50, counters, invoke, release
    };
    assert(!cao_native_register(n, &demo));
    cao_tape_binding b = {
        .package = "demo", .service = 50, .method = 1, .argc = 2,
        .arg_width = {1, 2}, .arg_tag = {1, -17}, .out_width = 2, .out_tag = 2
    };
    assert(!cao_tape_move(&t, -2));
    for (uint16_t m = 1; m <= 5; ++m) {
        b.method = m;
        put(&t, 0, 0xff);
        put(&t, 1, 0xff);
        put(&t, 2, 0xa1);
        put(&t, 3, 0x56);
        put(&t, 4, 0x34);
        put(&t, 5, 0x77);
        assert(!cao_tape_call(&t, n, &b));
        unsigned expected[] = {0, 0, 0x1234, 0xff03, 0xff02, 0xff02};
        assert(at(&t, 0) == (expected[m] & 0xff));
        assert(at(&t, 1) == expected[m] >> 8);
        assert(at(&t, 2) == (m == 1 ? 0x89 : 0xa1));
        assert(at(&t, 3) == (m == 1 ? 0xab : 0x56));
        assert(at(&t, 4) == 0x34 && at(&t, 5) == 0x77);
    }
    assert(counters[0] == 5 && counters[1] == 5);
    b.method = 1;
    b.service = 51;
    assert(!cao_tape_call(&t, n, &b));
    assert(at(&t, 0) == 1 && at(&t, 1) == 0xff);
    assert(at(&t, 2) == 0xa1 && at(&t, 3) == 0x56);
    assert(counters[0] == 5 && counters[1] == 5);

    uint8_t rejected = 0x44;
    uint16_t status = 0;
    assert(!cao_native_try_call(n, "unknown", 50, 1, NULL, 0, &rejected, 1, -1, &status));
    assert(status == CAO_NATIVE_STATUS_ROUTE && rejected == 0x44);

    /* Crossing allocation boundaries and tape origin preserves bytes. */
    assert(!cao_tape_move(&t, -5000));
    assert(cao_tape_get(&t) == 0);
    assert(!cao_tape_set(&t, 0x1a2));
    assert(!cao_tape_move(&t, 15000));
    assert(cao_tape_get(&t) == 0);
    assert(!cao_tape_set(&t, 0x123));
    assert(!cao_tape_move(&t, -15000));
    assert(cao_tape_get(&t) == 0xa2);
    assert(!cao_tape_move(&t, 5002));
    assert(cao_tape_get(&t) == 0xa1);
    assert(!cao_tape_move(&t, CAO_TAPE_SIDE_CELLS - 1));
    assert(!cao_tape_set(&t, 0x61));
    assert(cao_tape_move(&t, 1));
    assert(cao_tape_call(&t, n, &b));
    assert(cao_tape_get(&t) == 0x61 && counters[0] == 5);
    assert(!cao_tape_move(&t, -(int)(2 * CAO_TAPE_SIDE_CELLS - 1)));
    assert(cao_tape_get(&t) == 0);
    assert(cao_tape_move(&t, -1));
    assert(cao_tape_get(&t) == 0);

    /* Exact test input: 0x00, 0xff, EOF. Expected stdout: 00 ff 32 35 35 0a. */
    assert(!cao_tape_read(&t) && cao_tape_get(&t) == 0);
    assert(!cao_tape_emit(&t, 0));
    assert(!cao_tape_read(&t) && cao_tape_get(&t) == 255);
    assert(!cao_tape_emit(&t, 0));
    assert(!cao_tape_read(&t) && cao_tape_get(&t) == 255);
    assert(!cao_tape_emit(&t, 1));
    cao_tape_close(&t);
    cao_native_close(n);
    return 0;
}
