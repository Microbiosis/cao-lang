/* SPDX-License-Identifier: MIT */
extern const int cao_ro_bias;
extern int cao_post_bias(int);
/* Retain ordinary .rodata together with the compiler's .eh_frame. */
static const int demo_readonly __attribute__((used)) = 7;
int cao_test_bias(int value) {
    return cao_post_bias(value + cao_ro_bias);
}
