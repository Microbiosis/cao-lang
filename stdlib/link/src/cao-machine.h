// SPDX-License-Identifier: MIT
#ifndef CAO_LINK_MACHINE_H
#define CAO_LINK_MACHINE_H
#include <stddef.h>
#include <stdint.h>
/* Locate the unmodified executable slot; win=0 Linux ELF, win=1 Windows PE. */
int cao_machine_slot(const uint8_t*,size_t,size_t*,int*);
int cao_machine_emit(const char *path,const uint8_t *src,size_t n,unsigned sites,
                     int win,uint8_t *out,size_t cap,size_t *used);
#endif
