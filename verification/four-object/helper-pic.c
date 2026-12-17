/* SPDX-License-Identifier: MIT */
extern const int cao_ro_bias;
extern int cao_post_bias(int);
int cao_test_bias(int value) {
    return cao_post_bias(value + cao_ro_bias);
}
