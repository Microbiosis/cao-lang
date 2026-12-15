// SPDX-License-Identifier: MIT
#include "cao-static-provider.h"

/* Distinct compile-time sections test cross-section branch and constant references. */
static const uint16_t offsets[8]={3,11,5,23,17,29,7,13};
__attribute__((noinline,visibility("hidden")))
unsigned ember_adjust(unsigned v) {
    return v*2u+offsets[v&7u];
}

cao_static_provider_entry cao_ember_provider;
int cao_ember_provider(uint16_t service,uint16_t method,const uint8_t *p,size_t n,
                       uint8_t *out,size_t *out_n,uint16_t *status) {
    if(service!=44||method!=1||n!=3||p[0]!=2){*status=1;return 0;}
    unsigned v=(unsigned)p[1]|((unsigned)p[2]<<8);
    unsigned result=ember_adjust(v);
    if(result>65535u){*status=6;return 0;}
    out[0]=2;out[1]=(uint8_t)result;out[2]=(uint8_t)(result>>8);*out_n=3;
    return 0;
}
