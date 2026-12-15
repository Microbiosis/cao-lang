#ifndef CAO_NATIVE_H
#define CAO_NATIVE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define CAO_NATIVE_ABI_VERSION UINT32_C(1)
#define CAO_NATIVE_BUILTIN_VERSION "0.4.0"
#define CAO_NATIVE_BUILTIN_LAST_SERVICE 11u
#define CAO_NATIVE_MAX_PAYLOAD ((size_t)8388608u)

typedef struct cao_native cao_native;

/*
 * Provider descriptors are registered explicitly. A session copies the
 * descriptor, but the strings and user context must remain valid until
 * close. The runtime does not acquire the provider context.
 *
 * invoke() returns zero when it has produced a provider-level status
 * (also zero on success), or nonzero on a backend failure. For any
 * non-NULL pointer assigned to *result, release() is called exactly
 * once, including on errors. Only publish owned, readable buffers;
 * callback result/status/size start at NULL/0/0. Neither callback may
 * close or modify the containing session.
 */
typedef struct cao_native_provider {
    uint32_t abi_version;
    const char *package;
    const char *version;
    uint16_t first_service, last_service;
    void *ctx;
    int (*invoke)(void *, uint16_t, uint16_t, const uint8_t *, size_t,
                  uint8_t **, size_t *, uint16_t *);
    void (*release)(void *, uint8_t *);
} cao_native_provider;

cao_native *cao_native_open(void);
int cao_native_register(cao_native *, const cao_native_provider *);
int cao_native_require(cao_native *, const char *package, const char *version);

/*
 * Invoke an exact package/route. The caller-owned output buffer is
 * unchanged on error. expected_tag=-1 expects raw bytes; a value in
 * [0,255] requires that leading tag and strips it before copying.
 * Each session permits synchronous calls; serialize use across threads.
 */
int cao_native_call(cao_native *, const char *package, uint16_t service,
                    uint16_t method, const uint8_t *req, size_t n,
                    uint8_t *out, size_t expected_n, int expected_tag);
/* These codes are reserved; providers should not use them. */
#define CAO_NATIVE_STATUS_ROUTE   UINT16_C(0xff01)
#define CAO_NATIVE_STATUS_LAYOUT  UINT16_C(0xff02)
#define CAO_NATIVE_STATUS_BACKEND UINT16_C(0xff03)

/*
 * A zero return means *status was set to a provider or reserved status.
 * Reportable failures are silent; the caller-owned output is unchanged.
 * A nonzero return indicates invalid runtime/API arguments.
 */
int cao_native_try_call(cao_native *, const char *package, uint16_t service,
                        uint16_t method, const uint8_t *req, size_t n,
                        uint8_t *out, size_t expected_n, int expected_tag,
                        uint16_t *status);
int cao_native_read(uint8_t *, size_t);
int cao_native_emit(const uint8_t *, size_t);
void cao_native_close(cao_native *);

#ifdef __cplusplus
}
#endif
#endif
