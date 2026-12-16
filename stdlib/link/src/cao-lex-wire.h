// SPDX-License-Identifier: MIT
#ifndef CAO_LEX_WIRE_H
#define CAO_LEX_WIRE_H
#include <stddef.h>
#include <stdint.h>

#define CAO_ABI_WIRE_MAGIC "CAB3"
enum { CAO_ABI_WIRE_HEADER=16, CAO_ABI_RAW_MAX=262144, CAO_LEX_WIRE_MAX=3*CAO_ABI_RAW_MAX+3,
       CAO_ABI_SIG_WIDTH=38, CAO_ABI_SIG_MAX=512*CAO_ABI_SIG_WIDTH+1 };
/* Decode length-independent Cao lexical receipts into NUL-terminated
 * words in place. Markers, token boundaries and comments were determined
 * by the frontend; this consumes only the framed representation. */
static inline int cao_lex_words(uint8_t **cursor,const uint8_t *end,char **words,int limit,int *count) {
    uint8_t *r=*cursor,*dest=r;
    int n=0,open=0;
    while(r<end){
        const int mark=*r++;
        if(mark==0xb0){
            if(r==end||!*r||*r==0xff)return -1;
            if(!open){
                if(n==limit)return -1;
                words[n++]=(char *)dest;open=1;
            }
            *dest++=*r++;
        }else if(mark==0xb1){
            if(!open)return -1;
            *dest++=0;open=0;
        }else if(mark==0xb2){
            if(open)return -1;
            *cursor=r;*count=n;return 1;
        }else if(mark==0xa8){
            return !n&&!open&&r==end?0:-1;
        }else return -1;
    }
    return -1;
}
#endif
