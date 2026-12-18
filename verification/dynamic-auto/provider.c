// SPDX-License-Identifier: MIT
extern int first_cao(int);
extern int second_cao(int);
extern volatile int mutable_initial, mutable_zero;
int cao_external_bias(int argument) {
    if (mutable_initial - mutable_zero != 7) return 12345;
    ++mutable_initial;
    ++mutable_zero;
    return second_cao(first_cao(argument));
}
