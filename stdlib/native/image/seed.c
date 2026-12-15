// SPDX-License-Identifier: MIT
// Native runtime seed for a read/execute image slot; no JIT and no opcode loop.
#include "cao-image.h"
#include "cao-tape.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern const uint8_t cao_image_slot[];
typedef struct Seed Seed;
typedef int (*Operation)(Seed *,int);
extern int cao_image_entry(Seed *);

struct Seed {
    Operation op[CI_OPS];
    cao_native *runtime;
    cao_tape tape;
    cao_tape_binding *bindings;
    uint32_t count;
};
_Static_assert(sizeof(Operation)==8,"x86-64 function pointer size");
_Static_assert(offsetof(Seed,op)==0,"direct-call context table starts at byte zero");

static int move(Seed*s,int n){return cao_tape_move(&s->tape,n);}
static int delta(Seed*s,int n){return cao_tape_set(&s->tape,(cao_tape_get(&s->tape)+(unsigned)n)&255u);}
static int value(Seed*s,int unused){(void)unused;return (int)cao_tape_get(&s->tape);}
static int zero(Seed*s,int unused){(void)unused;return cao_tape_set(&s->tape,0);}
static int rd(Seed*s,int unused){(void)unused;return cao_tape_read(&s->tape);}
static int out(Seed*s,int n){return cao_tape_emit(&s->tape,n);}
static int call(Seed*s,int i){
    if(i<0||(uint32_t)i>=s->count)return 1;
    return cao_tape_call(&s->tape,s->runtime,&s->bindings[i]);
}
static int checked_name(const uint8_t *s,size_t n){return s[0]&&memchr(s,0,n)!=NULL;}
static int16_t tag(const uint8_t*p) {
    uint16_t t=cao_image_u16(p);
    return t==UINT16_MAX?-1:t<128?(int16_t)t:-2;
}

#ifdef CAO_IMAGE_LAB
extern const cao_native_provider cao_lab_provider;
#endif
int main(void) {
    const uint8_t *p=cao_image_slot;
    const uint32_t used=cao_image_u32(p+16),code=cao_image_u32(p+20),
                   count=cao_image_u32(p+24),reqs=cao_image_u32(p+28);
    if(memcmp(p,CAO_IMAGE_SIGNATURE,16)||!code||count>512||reqs>32||
       used>CAO_IMAGE_SLOT||used<CAO_IMAGE_HEADER+1u||code>used-CAO_IMAGE_HEADER||
       used-CAO_IMAGE_HEADER-code!=reqs*CAO_IMAGE_LOOKUP+count*CAO_IMAGE_BIND){
        fputs("cao image: unlinked or invalid native seed\n",stderr);return 1;
    }
    Seed s={.op={move,delta,value,zero,rd,out,call},.count=count};
    s.bindings=count?calloc(count,sizeof *s.bindings):NULL;
    if(count&&!s.bindings)return 1;
    int ret=1;
    if(!(s.runtime=cao_native_open()))goto done;
    if(cao_tape_open(&s.tape))goto done;
    const uint8_t *m=p+CAO_IMAGE_HEADER+code;
    for(uint32_t i=0;i<reqs;++i,m+=CAO_IMAGE_LOOKUP){
        if(!checked_name(m,64)||!checked_name(m+64,32))goto done;
#ifdef CAO_IMAGE_LAB
        if(!strcmp((const char *)m,"cao-lab")&&cao_native_register(s.runtime,&cao_lab_provider))goto done;
#endif
        if(cao_native_require(s.runtime,(const char *)m,(const char *)m+64))goto done;
    }
    for(uint32_t i=0;i<count;++i,m+=CAO_IMAGE_BIND){
        cao_tape_binding *b=&s.bindings[i];
        if(!checked_name(m,64))goto done;
        b->package=(const char*)m;b->service=cao_image_u16(m+64);b->method=cao_image_u16(m+66);
        b->argc=cao_image_u16(m+68);b->out_width=cao_image_u16(m+70);b->out_tag=tag(m+72);
        if(b->argc>32||b->out_tag < -1)goto done;
        for(unsigned j=0;j<b->argc;++j){
            b->arg_width[j]=cao_image_u16(m+74+j*4u);b->arg_tag[j]=tag(m+76+j*4u);
            if(b->arg_tag[j] < -1)goto done;
        }
    }
    ret=cao_image_entry(&s);
done:
    cao_tape_close(&s.tape);
    cao_native_close(s.runtime);
    free(s.bindings);
    return ret;
}
