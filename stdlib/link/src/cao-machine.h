// SPDX-License-Identifier: MIT
#ifndef CAO_LINK_MACHINE_H
#define CAO_LINK_MACHINE_H
#include <stddef.h>
#include <stdint.h>
enum { CAO_IMAGE_LINUX_X64, CAO_IMAGE_WIN64, CAO_IMAGE_LINUX_A64, CAO_IMAGE_LINUX_RV64 };
/* Locate the unmodified executable slot and identify the sealed seed target. */
int cao_machine_slot(const uint8_t*,size_t,size_t*,int*);
int cao_machine_emit(const char *path,const uint8_t *src,size_t n,unsigned sites,
                     int target,uint8_t *out,size_t cap,size_t *used);
int cao_machine_emit_risc(const char*,const uint8_t*,size_t,unsigned,int,uint8_t*,size_t,size_t*);
#endif
