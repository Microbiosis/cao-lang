// SPDX-License-Identifier: MIT
#include "cao-static-provider.h"

cao_static_provider_entry cao_spark_provider;
int cao_spark_provider(uint16_t svc,uint16_t method,const uint8_t *p,size_t n,
                       uint8_t *out,size_t *out_n,uint16_t *status) {
    if(svc!=43||method!=1||n!=3||p[0]!=2){*status=1;return 0;}
    unsigned v=(unsigned)p[1]|((unsigned)p[2]<<8);
    if(v>(65535u-1u)/3u){*status=6;return 0;}
    v=v*3u+1u;
    out[0]=2;out[1]=(uint8_t)v;out[2]=(uint8_t)(v>>8);*out_n=3;
    return 0;
}
