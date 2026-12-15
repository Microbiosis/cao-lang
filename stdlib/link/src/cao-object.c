// SPDX-License-Identifier: MIT
#include "cao-object.h"
#include "cao-image.h"
#include <string.h>

static uint64_t u64(const uint8_t *p) {
    return cao_image_u32(p)|((uint64_t)cao_image_u32(p+4)<<32);
}
static int range(uint64_t off,uint64_t count,size_t n) {return off<=n&&count<=n-off;}
static int overlap(uint64_t l,uint64_t ln,uint64_t r,uint64_t rn){
    return ln&&rn&&l<r+rn&&r<l+ln;
}

int cao_object_parse(const uint8_t *p,size_t n,const char *entry,cao_object *out) {
    /* ELF64 LE / SysV, x86-64 ET_REL. Extended indices are not supported. */
    if(n<64||memcmp(p,"\177ELF\2\1\1\0\0",9)||cao_image_u16(p+16)!=1||
       cao_image_u16(p+18)!=62||cao_image_u32(p+20)!=1||u64(p+24)||u64(p+32)||
       cao_image_u32(p+48)||cao_image_u16(p+52)!=64||cao_image_u16(p+56)||
       cao_image_u16(p+58)!=64) return 1;
    const unsigned count=cao_image_u16(p+60), shstr=cao_image_u16(p+62);
    const uint64_t shoff=u64(p+40);
    if(count<4||count>256||!shstr||shstr>=count||!range(shoff,count*64u,n)||shoff<64)return 1;
    const uint8_t *sh=p+shoff;
    unsigned x=0, sym=0;
    for(unsigned i=0;i<count;++i){
        const uint8_t *s=sh+i*64u;
        uint32_t type=cao_image_u32(s+4);
        uint64_t flags=u64(s+8),off=u64(s+24),len=u64(s+32),align=u64(s+48);
        if((align&&(align&(align-1)))||u64(s+16)||(type!=8&&!range(off,len,n)))return 1;
        if(!i&&(type||flags||len))return 1;
        if(type!=8&&len){
            if(off<64||overlap(off,len,shoff,count*64u)||(align&&off%align))return 1;
            for(unsigned j=1;j<i;++j){
                const uint8_t *prev=sh+j*64u;
                if(cao_image_u32(prev+4)!=8&&overlap(off,len,u64(prev+24),u64(prev+32)))return 1;
            }
        }
        if(type==2){if(sym)return 1;sym=i;}
        if(type==4||type==9||type==17||type==18||type==19||type==11||type==6)return 1;
        if((flags&2u)&&len){
            if(x||type!=1||flags!=6||align>16||off<64)return 1;
            x=i;
        }
    }
    if(!x||!sym||cao_image_u32(sh+shstr*64u+4)!=3)return 1;
    const uint8_t *xs=sh+x*64u,*sy=sh+sym*64u;
    uint32_t si=cao_image_u32(sy+40);
    uint64_t sym_n=u64(sy+32),text_n=u64(xs+32);
    if(!si||si>=count||sym_n<48||sym_n%24u||u64(sy+56)!=24)return 1;
    const uint8_t *ss=sh+si*64u;
    if(cao_image_u32(ss+4)!=3||cao_image_u32(sy+44)>sym_n/24u)return 1;
    const uint8_t *str=p+u64(ss+24),*syms=p+u64(sy+24);
    const uint64_t str_n=u64(ss+32);
    if(!str_n||str[0]||str[str_n-1]||u64(syms)||u64(syms+8)||u64(syms+16))return 1;
    unsigned found=0;
    for(uint64_t i=0;i<sym_n;i+=24){
        const uint8_t *s=syms+i;
        const uint32_t no=cao_image_u32(s);
        const unsigned ndx=cao_image_u16(s+6),info=s[4];
        if(no>=str_n||!memchr(str+no,0,(size_t)(str_n-no))||(i&&!ndx)||
           (ndx>=count&&ndx!=0xfff1u)||s[5]>3)return 1;
        if(strcmp((const char *)str+no,entry))continue;
        const uint64_t off=u64(s+8),sz=u64(s+16);
        if(found++||ndx!=x||info!=0x12||s[5]||!sz||!range(off,sz,(size_t)text_n))return 1;
        out->entry=(size_t)off;
    }
    if(!found)return 1;
    out->text=p+u64(xs+24);out->size=(size_t)text_n;
    return 0;
}
