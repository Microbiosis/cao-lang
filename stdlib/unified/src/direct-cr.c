#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

/* UA1 service 5. Work on native task values; no wire protocol inside. */
unsigned ua_cr(uint16_t method, const uint8_t *p, size_t n,
               uint8_t **out, size_t *z)
{
    uint8_t records[24];
    size_t used = 0;
    unsigned pc[2] = {0, 0};
    uint8_t acc[2] = {0, 0};

    *out = NULL;
    *z = 0;
    if (method != 1) return 1;
    if (n != 24 || !p) return 2;
    /* Validate unreachable slots too, before any interpretation. */
    for (size_t i = 0; i < n; i += 2)
        if (p[i] > 3) return 2;

    while (pc[0] < 6 || pc[1] < 6) {
        for (unsigned t = 0; t < 2; ++t) {
            while (pc[t] < 6) {
                const size_t i = t * 12u + pc[t]++ * 2u;
                const unsigned op = p[i];
                if (op == 0) { pc[t] = 6; break; }
                if (op == 1) break;
                if (op == 2) {
                    acc[t] = (uint8_t)(acc[t] + p[i + 1]);
                } else {
                    records[used++] = (uint8_t)t;
                    records[used++] = acc[t];
                }
            }
        }
    }
    if (used) {
        uint8_t *result = malloc(used);
        if (!result) return 7;
        memcpy(result, records, used);
        *out = result;
        *z = used;
    }
    return 0;
}
