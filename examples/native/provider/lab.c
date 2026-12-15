// SPDX-License-Identifier: MIT
#include "cao-native.h"
#include <stdlib.h>

static int lab_call(void *data, uint16_t service, uint16_t method,
                    const uint8_t *req, size_t n,
                    uint8_t **out, size_t *out_n, uint16_t *status) {
    (void)data;
    *out=NULL; *out_n=0; *status=0;
    if(service!=42 || (method!=1 && method!=2)){*status=1;return 0;}
    if(method==1 && n==0){*status=2;return 0;}
    if(method==2 && (n!=3 || req[0]!=2)){*status=2;return 0;}
    unsigned v=0;
    if(method==1){
        for(size_t i=0;i<n;++i)v^=req[i];
    }else{
        v=(unsigned)req[1]+256u*req[2];
        if(v>65535u-7u){*status=6;return 0;}
        v+=7u;
    }
    const size_t len=method==1?1u:3u;
    uint8_t *b=malloc(len);
    if(!b){*status=7;return 0;}
    if(method==1)b[0]=(uint8_t)v;
    else {b[0]=2;b[1]=(uint8_t)v;b[2]=(uint8_t)(v>>8);}
    *out=b;*out_n=len;return 0;
}
static void lab_release(void *data, uint8_t *out) {(void)data; free(out);}

const cao_native_provider cao_lab_provider={
    .abi_version=1, .package="cao-lab", .version="1.0.0",
    .first_service=42, .last_service=42, .ctx=NULL,
    .invoke=lab_call, .release=lab_release,
};
