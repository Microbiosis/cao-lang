/* SPDX-License-Identifier: MIT */
unsigned shared[4];
unsigned *last_ptr=&shared[3];
unsigned large(void) {
    *last_ptr+=17;
    return *last_ptr+shared[0];
}
