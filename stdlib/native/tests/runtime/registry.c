#include "cao-native.h"
#undef NDEBUG
#include <assert.h>
#include <stdlib.h>
#include <string.h>

typedef struct { unsigned invokes, releases; } ctx;

static int invoke(void *p, uint16_t s, uint16_t m, const uint8_t *in,
                  size_t n, uint8_t **out, size_t *size, uint16_t *status) {
    ctx *c = p;
    assert(s == 100 && n == 1);
    ++c->invokes;
    if (m == 5) {
        *size = 2;
        return 0;
    }
    *out = malloc(2);
    assert(*out);
    (*out)[0] = m == 4 ? 2 : 1;
    (*out)[1] = (uint8_t)(in[0] ^ 0xffu);
    *size = 2;
    if (m == 2) *status = 7;
    if (m == 3) return -2;
    return 0;
}

static void release(void *p, uint8_t *out) {
    ++((ctx *)p)->releases;
    free(out);
}

int main(void) {
    cao_native *s = cao_native_open(), *other = cao_native_open();
    assert(s && other);
    ctx c = {0};
    const cao_native_provider p = { CAO_NATIVE_ABI_VERSION, "test-lib", "1.2.0",
                                     100, 101, &c, invoke, release };
    cao_native_provider bad = p;
    bad.abi_version = 2;
    assert(cao_native_register(s, &bad));
    assert(!cao_native_register(s, &p));
    assert(cao_native_register(s, &p));
    bad = p;
    bad.package = "range-overlap";
    bad.last_service = 102;
    assert(cao_native_register(s, &bad));
    bad.first_service = 9;
    bad.last_service = 15;
    assert(cao_native_register(s, &bad));
    bad.first_service = 0;
    assert(cao_native_register(s, &bad));
    assert(!cao_native_require(s, "test-lib", "1.2.0"));
    assert(!cao_native_require(s, "cao-unified", "0.3.0"));
    assert(cao_native_require(s, "cao-unified", "0.2.0"));
    assert(cao_native_require(s, "test-lib", "1.2.1"));
    assert(cao_native_require(other, "test-lib", "1.2.0"));

    uint8_t in = 0x07, out = 0;
    assert(!cao_native_call(s, "test-lib", 100, 1, &in, 1, &out, 1, 1));
    assert(out == 0xf8 && c.invokes == 1 && c.releases == 1);
    assert(cao_native_call(s, "test-lib", 100, 1, &in, 1, &out, 1, -1));
    assert(cao_native_call(s, "test-lib", 100, 2, &in, 1, &out, 1, 1));
    assert(cao_native_call(s, "test-lib", 100, 3, &in, 1, &out, 1, 1));
    assert(cao_native_call(s, "test-lib", 100, 4, &in, 1, &out, 1, 1));
    assert(cao_native_call(s, "test-lib", 100, 5, &in, 1, &out, 1, 1));
    assert(out == 0xf8 && c.invokes == 6 && c.releases == 5);
    assert(cao_native_call(s, "cao-unified", 100, 1, &in, 1, &out, 1, 1));
    assert(cao_native_call(s, "test-lib", 9, 1, &in, 1, &out, 1, 1));
    assert(cao_native_call(s, "test-lib", 100, 1, NULL, 1, &out, 1, 1));
    assert(cao_native_call(s, "test-lib", 100, 1, &in, 1, NULL, 1, 1));
    assert(cao_native_call(s, "test-lib", 100, 1, &in, 1, &out, 0, 256));
    assert(c.invokes == 6 && c.releases == 5);

    /* Stateful builtin service and per-session isolation. */
    uint8_t slot[2] = {1, 0};
    uint8_t set[5] = {1, 0, 2, 0xfa, 0x0a};
    uint8_t val[2] = {0, 0};
    assert(!cao_native_call(s, "cao-unified", 2, 0x40, set, sizeof set, val, 2, 2));
    assert(!memcmp(val, set + 3, sizeof val));
    assert(!cao_native_call(s, "cao-unified", 2, 0x41, slot, sizeof slot, val, 2, 2));
    assert(cao_native_call(other, "cao-unified", 2, 0x41, slot, sizeof slot, val, 2, 2));
    assert(!memcmp(val, set + 3, sizeof val));
    cao_native_close(s);
    cao_native_close(other);
    cao_native_close(NULL);
    return 0;
}
