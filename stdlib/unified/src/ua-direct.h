#ifndef UA_DIRECT_H
#define UA_DIRECT_H
#include <stddef.h>
#include <stdint.h>
unsigned ua_int(uint16_t,uint16_t,const uint8_t*,size_t,uint8_t**,size_t*);
unsigned ua_float(uint16_t,uint16_t,const uint8_t*,size_t,uint8_t**,size_t*);
unsigned ua_concurrency(uint16_t,uint16_t,const uint8_t*,size_t,uint8_t**,size_t*);
unsigned ua_cr(uint16_t,const uint8_t*,size_t,uint8_t**,size_t*);
unsigned ua_ct(uint16_t,const uint8_t*,size_t,uint8_t**,size_t*);
int ua_assemble(const uint8_t*,size_t,uint8_t**,size_t*);
#endif
