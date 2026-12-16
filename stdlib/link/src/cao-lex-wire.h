// SPDX-License-Identifier: MIT
#ifndef CAO_LEX_WIRE_H
#define CAO_LEX_WIRE_H
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define CAO_ABI_WIRE_MAGIC "CAB4"
enum { CAO_ABI_WIRE_HEADER=16, CAO_ABI_RAW_MAX=262144, CAO_LEX_WIRE_MAX=3*CAO_ABI_RAW_MAX+3,
       CAO_ABI_SIG_WIDTH=38, CAO_ABI_SIG_MAX=512*CAO_ABI_SIG_WIDTH+1 };
/* Native record-reader has already decoded markers and copied each word.
 * Use read-only word spans; additionally bound metadata at this boundary. */
static inline int cao_record_words(uint8_t **cursor,const uint8_t *end,char **words,int limit,int *count) {
    uint8_t *r=*cursor;
    int n=0;
    if(r==end)return -1;
    if(end-r==1&&*r==0xa8)return 0;
    while(r<end){
        if(!*r){*count=n;*cursor=r+1;return 1;}
        if(n==limit)return -1;
        uint8_t *z=memchr(r,0,(size_t)(end-r));
        if(!z)return -1;
        words[n++]=(char *)r;
        r=z+1;
    }
    return -1;
}
#endif
