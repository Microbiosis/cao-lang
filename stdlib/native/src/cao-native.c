/* Static provider dispatch. No frame serialization, host VM or child processes. */
#include "cao-native.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

enum { MAX_PROVIDERS = 64 };

struct cao_native {
    size_t count;
    void *builtin;
    cao_native_provider providers[MAX_PROVIDERS];
};

/* Internal entry points from the shared service implementation. */
void *cao_builtin_open(void);
int cao_builtin_invoke(void *, uint16_t, uint16_t, const uint8_t *, size_t,
                       uint8_t **, size_t *, uint16_t *);

static int diag(const char *msg) {
    fprintf(stderr, "cao-native: %s\n", msg);
    return 1;
}

static int route_diag(const char *pkg, uint16_t svc, uint16_t method,
                      const char *msg) {
    fprintf(stderr, "cao-native: %s service %u method %u: %s\n",
            pkg, (unsigned)svc, (unsigned)method, msg);
    return 1;
}

static int package_ok(const char *s) {
    int segment = 0;
    if (!s) return 0;
    for (size_t i = 0; s[i]; ++i) {
        const unsigned char c = (unsigned char)s[i];
        if (i >= 63) return 0;
        if (c == '-' || c == '.') {
            if (!segment) return 0;
            segment = 0;
        } else if ((c >= 'a' && c <= 'z') || c == '_' ||
                   (segment && c >= '0' && c <= '9')) {
            segment = 1;
        } else return 0;
    }
    return segment;
}

static int version_ok(const char *s) {
    unsigned dots = 0, digits = 0;
    if (!s) return 0;
    for (size_t i = 0; s[i]; ++i) {
        if (i >= 31) return 0;
        if (s[i] == '.') {
            if (!digits) return 0;
            ++dots;
            digits = 0;
        } else if (s[i] >= '0' && s[i] <= '9') ++digits;
        else return 0;
    }
    return dots == 2 && digits != 0;
}

static void builtin_release(void *ctx, uint8_t *p) {
    (void)ctx;
    free(p);
}

static const cao_native_provider *find(const cao_native *s, const char *pkg) {
    for (size_t i = 0; i < s->count; ++i)
        if (!strcmp(pkg, s->providers[i].package)) return s->providers + i;
    return NULL;
}

int cao_native_register(cao_native *s, const cao_native_provider *p) {
    if (!s || !p) return diag("missing session or provider");
    if (p->abi_version != CAO_NATIVE_ABI_VERSION)
        return diag("incompatible provider ABI version");
    if (!package_ok(p->package) || !version_ok(p->version) ||
        !p->first_service || p->first_service > p->last_service ||
        !p->invoke || !p->release) return diag("invalid provider descriptor");
    if (find(s, p->package)) {
        fprintf(stderr, "cao-native: duplicate provider package: %s\n", p->package);
        return 1;
    }
    for (size_t i = 0; i < s->count; ++i) {
        const cao_native_provider *q = s->providers + i;
        if (p->first_service <= q->last_service && q->first_service <= p->last_service) {
            fprintf(stderr, "cao-native: provider service range overlaps: %s and %s\n",
                    p->package, q->package);
            return 1;
        }
    }
    if (s->count == MAX_PROVIDERS) return diag("provider registry is full");
    s->providers[s->count++] = *p;
    return 0;
}

cao_native *cao_native_open(void) {
    cao_native *s = calloc(1, sizeof *s);
    if (!s || !(s->builtin = cao_builtin_open())) {
        free(s);
        diag("could not allocate a library session");
        return NULL;
    }
    const cao_native_provider builtin = {
        CAO_NATIVE_ABI_VERSION, "cao-unified", "0.3.0", 1, 9, s->builtin,
        cao_builtin_invoke, builtin_release
    };
    if (cao_native_register(s, &builtin)) {
        cao_native_close(s);
        return NULL;
    }
#ifdef _WIN32
    int previous_in = _setmode(_fileno(stdin), _O_BINARY);
    if (previous_in == -1 || _setmode(_fileno(stdout), _O_BINARY) == -1) {
        if (previous_in != -1) (void)_setmode(_fileno(stdin), previous_in);
        cao_native_close(s);
        diag("could not enable binary standard input and output");
        return NULL;
    }
#endif
    return s;
}

int cao_native_require(cao_native *s, const char *pkg, const char *version) {
    if (!s || !package_ok(pkg) || !version_ok(version))
        return diag("invalid provider requirement");
    const cao_native_provider *p = find(s, pkg);
    if (!p) {
        fprintf(stderr, "cao-native: required provider %s %s is not registered\n", pkg, version);
        return 1;
    }
    if (strcmp(p->version, version)) {
        fprintf(stderr, "cao-native: provider %s version mismatch: expected %s, got %s\n",
                pkg, version, p->version);
        return 1;
    }
    return 0;
}

int cao_native_call(cao_native *s, const char *pkg, uint16_t service,
                    uint16_t method, const uint8_t *req, size_t n,
                    uint8_t *out, size_t expected_n, int expected_tag) {
    if (!s || !package_ok(pkg)) return diag("invalid native call target");
    if (!service || !method || (!req && n) || (!out && expected_n) ||
        n > CAO_NATIVE_MAX_PAYLOAD || expected_tag < -1 || expected_tag > 255 ||
        expected_n > CAO_NATIVE_MAX_PAYLOAD - (size_t)(expected_tag >= 0))
        return route_diag(pkg, service, method, "invalid native call arguments");
    const cao_native_provider *p = find(s, pkg);
    if (!p) return route_diag(pkg, service, method, "provider is not registered");
    if (service < p->first_service || service > p->last_service)
        return route_diag(pkg, service, method, "service does not belong to this provider");

    uint8_t *result = NULL;
    size_t size = 0;
    uint16_t status = 0;
    const size_t offset = (size_t)(expected_tag >= 0);
    const int result_code = p->invoke(p->ctx, service, method, req, n,
                                      &result, &size, &status);
    int rc = 0;
    if (result_code) {
        fprintf(stderr, "cao-native: %s service %u method %u: backend error %d\n",
                pkg, (unsigned)service, (unsigned)method, result_code);
        rc = 1;
    } else if (status) {
        fprintf(stderr, "cao-native: %s service %u method %u: library status %u\n",
                pkg, (unsigned)service, (unsigned)method, (unsigned)status);
        rc = 1;
    } else if (size != expected_n + offset || (size && !result)) {
        fprintf(stderr, "cao-native: %s service %u method %u: expected %zu response bytes, got %zu%s\n",
                pkg, (unsigned)service, (unsigned)method, expected_n + offset,
                size, size && !result ? " (missing buffer)" : "");
        rc = 1;
    } else if (offset && result[0] != (uint8_t)expected_tag) {
        fprintf(stderr, "cao-native: %s service %u method %u: expected result tag %d, got %u\n",
                pkg, (unsigned)service, (unsigned)method, expected_tag,
                (unsigned)result[0]);
        rc = 1;
    } else if (expected_n) {
        memmove(out, result + offset, expected_n);
    }
    if (result) p->release(p->ctx, result);
    return rc;
}

int cao_native_read(uint8_t *p, size_t n) {
    if (!p && n) return diag("invalid input buffer");
    if (n && fread(p, 1, n, stdin) != n)
        return diag(ferror(stdin) ? "standard input read failed" : "short standard input");
    return 0;
}

int cao_native_emit(const uint8_t *p, size_t n) {
    if (!p && n) return diag("invalid output buffer");
    if ((n && fwrite(p, 1, n, stdout) != n) || fflush(stdout))
        return diag("standard output write failed");
    return 0;
}

void cao_native_close(cao_native *s) {
    if (!s) return;
    free(s->builtin);
    free(s);
}
