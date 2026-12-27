/* SPDX-License-Identifier: MIT */
extern unsigned small(void), large(void);
unsigned cao_pfn(unsigned a,unsigned b) {
    unsigned x=small(), y=large();
    return a+b+x+y;
}
