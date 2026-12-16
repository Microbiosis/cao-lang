// SPDX-License-Identifier: MIT
#include "cao-machine.h"
#include "cao-source.h"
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

typedef struct {
    uint8_t *code;size_t n,cap;
    size_t backs[120],jumps[120];
    unsigned depth;
    int win,error,pending;
    char kind;
} Writer;
static void bytes(Writer*w,const uint8_t*p,size_t n) {
    if(w->error)return;
    if(n>w->cap-w->n){w->error=1;return;}
    memcpy(w->code+w->n,p,n);w->n+=n;
}
static void op8(Writer*w,unsigned b){uint8_t v=(uint8_t)b;bytes(w,&v,1);}
static void imm(Writer*w,uint32_t a){uint8_t v[4];cao_image_p32(v,a);bytes(w,v,4);}
static void patch(Writer*w,size_t offset,size_t dest) {
    if(w->error||offset+4>w->n||dest>w->n){w->error=1;return;}
    int32_t diff=(int32_t)dest-(int32_t)(offset+4);
    cao_image_p32(w->code+offset,(uint32_t)diff);
}
static void ret(Writer*w,unsigned value) {
    op8(w,0xb8);imm(w,value);                                  /* mov eax, code */
    if(w->win)bytes(w,(uint8_t[]){0x48,0x83,0xc4,32},4);        /* Win64 shadow space */
    bytes(w,(uint8_t[]){0x41,0x5c,0xc3},3);                     /* pop r12; ret */
}
static void callop(Writer*w,unsigned index,int arg,int check) {
    bytes(w,(uint8_t[]){0x4c,0x89,w->win?0xe1:0xe7},3);        /* arg0 = r12 */
    op8(w,w->win?0xba:0xbe);imm(w,(uint32_t)arg);                /* arg1 = imm32 */
    bytes(w,(uint8_t[]){0x41,0xff,0x54,0x24,(uint8_t)(index*8)},5); /* call [r12+fn] */
    if(check){
        bytes(w,(uint8_t[]){0x85,0xc0,0x74,w->win?12:8},4);   /* test eax; jz over early exit */
        ret(w,1);
    }
}
static void flush(Writer*w) {
    if(w->pending)callop(w,w->kind=='m'?CI_MOVE:CI_DELTA,w->pending,1);
    w->pending=0;
}
static int event(void*ctx,char op,unsigned index) {
    Writer *w=ctx;
    if(op=='+'||op=='-'){
        if(w->kind!='a')flush(w);
        w->kind='a';w->pending=(w->pending+(op=='+'?1:255))&255;
        return w->error;
    }
    if(op=='>'||op=='<'){
        int v=op=='>'?1:-1;
        if(w->kind!='m'||w->pending*v<0||w->pending==16*v)flush(w);
        w->kind='m';w->pending+=v;
        return w->error;
    }
    flush(w);
    switch(op){
    case 'Z':callop(w,CI_ZERO,0,1);break;
    case ',':callop(w,CI_READ,0,1);break;
    case '.':callop(w,CI_EMIT,0,1);break;
    case 'N':callop(w,CI_EMIT,1,1);break;
    case 'C':callop(w,CI_CALL,(int)index,1);break;
    case '[':{
        if(w->depth>=120)return 1;
        w->backs[w->depth]=w->n;
        callop(w,CI_GET,0,0);
        bytes(w,(uint8_t[]){0x85,0xc0,0x0f,0x84},4);             /* jz exit */
        w->jumps[w->depth++]=w->n;imm(w,0);break;
    }
    case ']':{
        if(!w->depth)return 1;
        --w->depth;
        op8(w,0xe9);size_t back=w->n;imm(w,0);                  /* jmp to test */
        patch(w,back,w->backs[w->depth]);
        patch(w,w->jumps[w->depth],w->n);break;
    }
    default:return 1;
    }
    return w->error;
}
int cao_machine_emit(const char *path,const uint8_t *src,size_t n,unsigned sites,
                     int target,uint8_t*out,size_t cap,size_t*used) {
    if(target==CAO_IMAGE_LINUX_A64||target==CAO_IMAGE_LINUX_RV64)
        return cao_machine_emit_risc(path,src,n,sites,target,out,cap,used);
    if(target!=CAO_IMAGE_LINUX_X64&&target!=CAO_IMAGE_WIN64)return 1;
    int win=target==CAO_IMAGE_WIN64;
    Writer w={.code=out,.cap=cap,.win=win};
    bytes(&w,(uint8_t[]){0x41,0x54,0x49,0x89,win?0xcc:0xfc},5); /* push r12; mov r12,arg0 */
    if(win)bytes(&w,(uint8_t[]){0x48,0x83,0xec,32},4);
    if(cao_source_walk(path,src,n,sites,event,&w)||w.depth||w.error)
        goto bad;
    flush(&w);ret(&w,0);
    if(w.error)goto bad;
    *used=w.n;return 0;
bad:
    fputs("cao: direct x86-64 image generation failed or program exceeds seed slot\n",stderr);
    return 1;
}
