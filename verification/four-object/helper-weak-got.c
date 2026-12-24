/* SPDX-License-Identifier: MIT */
extern const int cao_ro_bias;
extern int cao_post_bias(int);
extern const int optional_feature __attribute__((weak));
int cao_test_bias(int value) {
    const int *p = &optional_feature;
    /* Expose the address load as a canonical GOT MOV in this fixture,
       rather than an unsupported direct memory comparison. */
    __asm__ volatile("" : "+r"(p));
    if (p) return -1;
    return cao_post_bias(value + cao_ro_bias);
}
