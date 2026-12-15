// SPDX-License-Identifier: MIT
// AArch64 AAPCS64 and RISC-V LP64 machine-code emitters for sealed ELF images.
#include "cao-machine.h"
#include "cao-image.h"
#include "cao-source.h"

#include <stdio.h>

typedef struct {
    uint8_t *out;
    size_t n,cap,fail;
    size_t backs[120],jumps[120];
    unsigned depth;
    int arm,error,pending;
    char kind;
} Writer;

static void op(Writer *w,uint32_t insn) {
    if(w->error)return;
    if(w->cap-w->n<4){w->error=1;return;}
    cao_image_p32(w->out+w->n,insn);
    w->n+=4;
}
static void fail_at(Writer *w) {
    const size_t at=w->n;
    /* Temporary singly-linked patch chain, encoded as offset+1. No table
       allocation and no assumptions about the number of checked calls. */
    op(w,(uint32_t)w->fail);
    if(!w->error)w->fail=at+1u;
}

static uint32_t rv_i(int imm,unsigned rs1,unsigned funct3,unsigned rd,unsigned opc) {
    return (((uint32_t)imm & 4095u)<<20)|(rs1<<15)|(funct3<<12)|(rd<<7)|opc;
}
static uint32_t rv_sd(unsigned off,unsigned rs2) {
    return ((off>>5)<<25)|(rs2<<20)|(2u<<15)|(3u<<12)|((off&31u)<<7)|0x23u;
}
/* Encode BEQ/BNE a0,zero,+8, skipping the following JAL when appropriate. */
static uint32_t rv_b8(unsigned nonzero) {
    return (10u<<15)|(nonzero<<12)|(4u<<8)|0x63u;
}
static void jump(Writer *w,size_t at,size_t to,uint32_t arm_kind) {
    if(w->error)return;
    if(at>w->n||w->n-at<4||to>w->n||(at&3u)||(to&3u)){
        w->error=1;return;
    }
    const int32_t d=(int32_t)to-(int32_t)at;
    const uint32_t bits=(uint32_t)d;
    uint32_t insn;
    if(w->arm){
        if(arm_kind==0x14000000u) {
            if(d < -134217728 || d >= 134217728){w->error=1;return;}
            insn=arm_kind|((bits>>2)&0x03ffffffu);
        }else{
            if(d < -1048576 || d >= 1048576){w->error=1;return;}
            insn=arm_kind|(((bits>>2)&0x7ffffu)<<5);
        }
    }else{
        if(d < -1048576 || d >= 1048576){w->error=1;return;}
        /* JAL x0, signed pc-relative displacement. */
        insn=((bits&0x100000u)<<11)|((bits&0x7feu)<<20)|
             ((bits&0x800u)<<9)|(bits&0xff000u)|0x6fu;
    }
    cao_image_p32(w->out+at,insn);
}

static void prologue(Writer *w) {
    if(w->arm) {
        op(w,0xa9bf7bf3u); /* stp x19,x30,[sp,#-16]! */
        op(w,0xaa0003f3u); /* mov x19,x0 */
    }else{
        op(w,rv_i(-16,2,0,2,0x13u)); /* addi sp,sp,-16 */
        op(w,rv_sd(0,8));            /* sd s0,0(sp) */
        op(w,rv_sd(8,1));            /* sd ra,8(sp) */
        op(w,rv_i(0,10,0,8,0x13u));  /* mv s0,a0 */
    }
}
static void ret(Writer *w,unsigned value) {
    if(w->arm){
        op(w,0x52800000u|(value<<5)); /* mov w0,#value */
        op(w,0xa8c17bf3u);            /* ldp x19,x30,[sp],#16 */
        op(w,0xd65f03c0u);            /* ret */
    }else{
        op(w,rv_i((int)value,0,0,10,0x13u)); /* li a0,value */
        op(w,rv_i(0,2,3,8,0x03u));          /* ld s0,0(sp) */
        op(w,rv_i(8,2,3,1,0x03u));          /* ld ra,8(sp) */
        op(w,rv_i(16,2,0,2,0x13u));         /* addi sp,sp,16 */
        op(w,rv_i(0,1,0,0,0x67u));          /* ret */
    }
}
static void callop(Writer *w,unsigned index,int arg,int check) {
    if(w->arm){
        op(w,0xaa1303e0u);                         /* mov x0,x19 */
        op(w,(arg<0?0x12800001u:0x52800001u)|
             (((uint32_t)(arg<0?~arg:arg)&65535u)<<5)); /* movn/movz w1 */
        op(w,0xf9400270u|(index<<10));            /* ldr x16,[x19,index*8] */
        op(w,0xd63f0200u);                        /* blr x16 */
        if(check)fail_at(w);                      /* cbnz w0, fail */
    }else{
        op(w,rv_i(0,8,0,10,0x13u));           /* mv a0,s0 */
        op(w,rv_i(arg,0,0,11,0x13u));         /* li a1,arg */
        op(w,rv_i(8*(int)index,8,3,5,0x03u)); /* ld t0,index*8(s0) */
        op(w,rv_i(0,5,0,1,0x67u));           /* jalr ra,0(t0) */
        if(check){op(w,rv_b8(0));fail_at(w);} /* beq a0,zero,+8; jal x0,fail */
    }
}
static void flush(Writer *w) {
    if(w->pending)callop(w,w->kind=='m'?CI_MOVE:CI_DELTA,w->pending,1);
    w->pending=0;
}
static int event(void *ctx,char c,unsigned index) {
    Writer *w=ctx;
    if(c=='+'||c=='-'){
        if(w->kind!='a')flush(w);
        w->kind='a';w->pending=(w->pending+(c=='+'?1:255))&255;
        return w->error;
    }
    if(c=='>'||c=='<'){
        const int step=c=='>'?1:-1;
        if(w->kind!='m'||w->pending*step<0||w->pending==16*step)flush(w);
        w->kind='m';w->pending+=step;
        return w->error;
    }
    flush(w);
    switch(c){
    case 'Z':callop(w,CI_ZERO,0,1);break;
    case ',':callop(w,CI_READ,0,1);break;
    case '.':callop(w,CI_EMIT,0,1);break;
    case 'N':callop(w,CI_EMIT,1,1);break;
    case 'C':callop(w,CI_CALL,(int)index,1);break;
    case '[':
        if(w->depth>=sizeof w->backs/sizeof *w->backs)return 1;
        w->backs[w->depth]=w->n;
        callop(w,CI_GET,0,0);
        if(!w->arm)op(w,rv_b8(1)); /* bne a0,zero,+8; jal x0,exit */
        w->jumps[w->depth++]=w->n;op(w,0);
        break;
    case ']':{
        if(!w->depth)return 1;
        --w->depth;
        const size_t at=w->n;op(w,0);
        jump(w,at,w->backs[w->depth],0x14000000u);
        jump(w,w->jumps[w->depth],w->n,0x34000000u);
        break;
    }
    default:return 1;
    }
    return w->error;
}

int cao_machine_emit_risc(const char *path,const uint8_t *src,size_t n,unsigned sites,
                          int target,uint8_t *out,size_t cap,size_t *used) {
    Writer w={.out=out,.cap=cap,.arm=target==CAO_IMAGE_LINUX_A64};
    if(cap>CAO_IMAGE_SLOT||(target!=CAO_IMAGE_LINUX_A64&&target!=CAO_IMAGE_LINUX_RV64))
        return 1;
    prologue(&w);
    if(cao_source_walk(path,src,n,sites,event,&w)||w.depth||w.error)goto bad;
    flush(&w);ret(&w,0);
    if(w.fail){
        const size_t fail=w.n;
        ret(&w,1);
        while(w.fail&&!w.error){
            const size_t at=w.fail-1;
            w.fail=cao_image_u32(w.out+at);
            jump(&w,at,fail,0x35000000u);
        }
    }
    if(w.error)goto bad;
    *used=w.n;return 0;
bad:
    fprintf(stderr,"cao: direct %s image generation failed or program exceeds seed slot\n",
        w.arm?"ARM64":"RISC-V64");
    return 1;
}
