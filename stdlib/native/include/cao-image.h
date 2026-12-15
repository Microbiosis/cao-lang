// SPDX-License-Identifier: MIT
#ifndef CAO_IMAGE_H
#define CAO_IMAGE_H
#include <stddef.h>
#include <stdint.h>
#define CAO_IMAGE_SIGNATURE "CAOIMGX64V1:::::"
#define CAO_IMAGE_SLOT 1048576u
#define CAO_IMAGE_HEADER 32u
#define CAO_IMAGE_LOOKUP 96u
#define CAO_IMAGE_BIND 202u
enum { CI_MOVE, CI_DELTA, CI_GET, CI_ZERO, CI_READ, CI_EMIT, CI_CALL, CI_OPS };
static inline uint16_t cao_image_u16(const uint8_t *p) {
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1]<<8));
}
static inline uint32_t cao_image_u32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1]<<8) | ((uint32_t)p[2]<<16) | ((uint32_t)p[3]<<24);
}
static inline void cao_image_p16(uint8_t *p,uint16_t v) {
    p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8);
}
static inline void cao_image_p32(uint8_t *p,uint32_t v) {
    for(unsigned i=0;i<4;++i)p[i]=(uint8_t)(v>>(8*i));
}
#endif
