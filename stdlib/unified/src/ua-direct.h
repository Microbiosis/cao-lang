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
static inline uint16_t ua_get16(const uint8_t *p){return (uint16_t)((unsigned)p[0]|(unsigned)p[1]<<8);}
static inline int32_t ua_get_i16(const uint8_t *p){uint16_t v=ua_get16(p);return v<32768u?v:(int32_t)v-65536;}
static inline void ua_put16(uint8_t *p,uint16_t v){p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8);}
unsigned ua_i16_binary(unsigned,const uint8_t*,const uint8_t*,uint8_t*);
unsigned ua_f16_binary(unsigned,const uint8_t*,const uint8_t*,uint8_t*);
int ua_f16_valid(const uint8_t*);
unsigned ua_spatial(uint16_t,uint16_t,const uint8_t*,size_t,uint8_t**,size_t*);
#endif
