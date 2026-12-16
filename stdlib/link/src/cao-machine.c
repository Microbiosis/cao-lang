// SPDX-License-Identifier: MIT
#include "cao-machine.h"
#include "cao-image.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int span(size_t n,uint64_t start,uint64_t count) {
    return start<=n && count<=n-start;
}
static uint64_t u64(const uint8_t*p) {
    return (uint64_t)cao_image_u32(p)|((uint64_t)cao_image_u32(p+4)<<32);
}
static int range(uint64_t off,uint64_t n,uint64_t slot) {
    return off<=slot && slot-off<=n && CAO_IMAGE_SLOT<=n-(slot-off);
}
int cao_machine_slot(const uint8_t*p,size_t n,size_t *out,int *target) {
    if(!p||!out||!target||n<CAO_IMAGE_SLOT||n>32u*1024u*1024u)return 1;
    int rx=0,elf=0;
    const char *signature;
    if(!memcmp(p,"\177ELF\2\1\1",7)&&cao_image_u16(p+16)==2){
        switch(cao_image_u16(p+18)) {
        case 62: *target=CAO_IMAGE_LINUX_X64;signature=CAO_IMAGE_LX64_SIGNATURE;break;
        case 183: *target=CAO_IMAGE_LINUX_A64;signature=CAO_IMAGE_A64_SIGNATURE;break;
        case 243: *target=CAO_IMAGE_LINUX_RV64;signature=CAO_IMAGE_RV64_SIGNATURE;break;
        default: return 1;
        }
        elf=1;
    }else if(p[0]=='M'&&p[1]=='Z'){
        *target=CAO_IMAGE_WIN64;signature=CAO_IMAGE_X64_SIGNATURE;
    }else return 1;
    size_t slot=0;unsigned found=0;
    const size_t end=n-CAO_IMAGE_SLOT+1;
    for(size_t next=0;next<end;){
        const uint8_t *candidate=memchr(p+next,'C',end-next);
        if(!candidate)break;
        const size_t i=(size_t)(candidate-p);
        next=i+1;
        if(memcmp(candidate,signature,16))continue;
        if(cao_image_u32(p+i+16)||cao_image_u32(p+i+20)||
           cao_image_u32(p+i+24)||cao_image_u32(p+i+28)||p[i+32]!=0xcc)continue;
        if(++found>1)return 1;
        slot=i;
    }
    if(found!=1)return 1;
    if(elf){
        unsigned entry=cao_image_u16(p+54),count=cao_image_u16(p+56);
        uint64_t at=u64(p+32);
        if(entry!=56||!count||!span(n,at,(uint64_t)entry*count))return 1;
        for(unsigned i=0;i<count;++i){
            const uint8_t*q=p+(size_t)at+i*56u;
            unsigned type=cao_image_u32(q),flags=cao_image_u32(q+4);
            if(type!=1)continue;
            if((flags&3u)==3u)return 1;
            uint64_t off=u64(q+8),sz=u64(q+32);
            if(!span(n,off,sz))return 1;
            if((flags&7u)==5u&&range(off,sz,slot)){
                if(*target!=CAO_IMAGE_LINUX_X64 && ((u64(q+16)+slot-off)&3u))return 1;
                ++rx;
            }
        }
    }else{
        size_t at=cao_image_u32(p+60);
        if(!span(n,at,26)||memcmp(p+at,"PE\0\0",4)||
           cao_image_u16(p+at+4)!=0x8664u||cao_image_u16(p+at+24)!=0x20bu)return 1;
        unsigned count=cao_image_u16(p+at+6),opt=cao_image_u16(p+at+20);
        if(opt<2||!span(n,at+24,(uint64_t)opt+count*40u))return 1;
        for(unsigned i=0;i<count;++i){
            const uint8_t*q=p+at+24+opt+i*40u;
            uint32_t flags=cao_image_u32(q+36),off=cao_image_u32(q+20),sz=cao_image_u32(q+16);
            if((flags&0xa0000000u)==0xa0000000u||!span(n,off,sz))return 1;
            if((flags&0xe0000000u)==0x60000000u&&range(off,sz,slot))++rx;
        }
    }
    if(rx!=1)return 1;
    *out=slot;return 0;
}
