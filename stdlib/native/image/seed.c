// SPDX-License-Identifier: MIT
// Native runtime seed for a read/execute image slot; no JIT and no opcode loop.
#define _POSIX_C_SOURCE 200809L
#include "cao-image.h"
#include "cao-tape.h"
#ifdef CAO_IMAGE_OBJECTS
#include "cao-static-provider.h"
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <sys/stat.h>
#ifdef _WIN32
#include <io.h>
#define OPEN _open
#define CLOSE _close
#define REPLACE_FD _dup2
#define STDOUT_FD _fileno(stdout)
#define BINARY _O_BINARY
#else
#include <unistd.h>
#define OPEN open
#define CLOSE close
#define REPLACE_FD dup2
#define STDOUT_FD fileno(stdout)
#define BINARY 0
#endif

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
    int buffered;
};
_Static_assert(sizeof(Operation)==8,"64-bit native function pointer size");
_Static_assert(offsetof(Seed,op)==0,"direct-call context table starts at byte zero");

static int move(Seed*s,int n){return cao_tape_move(&s->tape,n);}
static int delta(Seed*s,int n){return cao_tape_set(&s->tape,(cao_tape_get(&s->tape)+(unsigned)n)&255u);}
static int value(Seed*s,int unused){(void)unused;return (int)cao_tape_get(&s->tape);}
static int zero(Seed*s,int unused){(void)unused;return cao_tape_set(&s->tape,0);}
static int rd(Seed*s,int unused){(void)unused;return cao_tape_read(&s->tape);}
static int out(Seed*s,int n){
    if(!s->buffered)return cao_tape_emit(&s->tape,n);
    unsigned b=cao_tape_get(&s->tape);
    return n?fprintf(stdout,"%u\n",b)<0:fputc((int)b,stdout)==EOF;
}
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
static const char *const bootstrap_targets[]={"win64","x64","arm64","rv64"};
static int bootstrap_target(const char *name) {
    for(unsigned i=0;i<4u;++i)if(!strcmp(name,bootstrap_targets[i]))return (int)i+1;
    return 0;
}

#ifdef CAO_IMAGE_OBJECTS
typedef struct { cao_static_provider_entry *entry; } StaticProvider;
_Static_assert(sizeof(cao_static_provider_entry *)==sizeof(uintptr_t),"SysV native entry pointer width");
static int static_invoke(void *ctx,uint16_t svc,uint16_t method,const uint8_t *req,size_t n,
                         uint8_t **out,size_t *out_n,uint16_t *status){
    StaticProvider *sp=ctx;
    uint8_t *buf=malloc(CAO_OBJECT_OUTPUT_MAX);
    if(!buf)return 1;
    int rc=sp->entry(svc,method,req,n,buf,out_n,status);
    if(rc||*out_n>CAO_OBJECT_OUTPUT_MAX){free(buf);return 1;}
    *out=buf;
    return 0;
}
static void static_release(void *ctx,uint8_t *out){(void)ctx;free(out);}
#endif

int main(int argc,char **argv) {
    const uint8_t *p=cao_image_slot;
    #ifdef CAO_IMAGE_OBJECTS
    StaticProvider providers[32];
    const uint32_t pkg_meta=CAO_IMAGE_LOOKUP+CAO_IMAGE_PROVIDER;
#else
    const uint32_t pkg_meta=CAO_IMAGE_LOOKUP;
#endif
    const uint32_t used=cao_image_u32(p+16),code=cao_image_u32(p+20),
                   count=cao_image_u32(p+24),reqs=cao_image_u32(p+28);
    if(memcmp(p,CAO_IMAGE_SIGNATURE,16)||!code||count>512||reqs>32||
       used>CAO_IMAGE_SLOT||used<CAO_IMAGE_HEADER+1u||code>used-CAO_IMAGE_HEADER||
       used-CAO_IMAGE_HEADER-code!=reqs*pkg_meta+count*CAO_IMAGE_BIND){
        fputs("cao image: unlinked or invalid native seed\n",stderr);return 1;
    }
    Seed s={.op={move,delta,value,zero,rd,out,call},.count=count};
    s.bindings=count?calloc(count,sizeof *s.bindings):NULL;
    if(count&&!s.bindings)return 1;
    int ret=1;
    if(!(s.runtime=cao_native_open()))goto done;
    if(cao_tape_open(&s.tape))goto done;
    const uint8_t *m=p+CAO_IMAGE_HEADER+code;
    for(uint32_t i=0;i<reqs;++i,m+=pkg_meta){
        if(!checked_name(m,64)||!checked_name(m+64,32))goto done;
#ifdef CAO_IMAGE_LAB
        if(!strcmp((const char *)m,"cao-lab")&&cao_native_register(s.runtime,&cao_lab_provider))goto done;
#endif
#ifdef CAO_IMAGE_OBJECTS
        const uint8_t *x=m+CAO_IMAGE_LOOKUP;
        const uint32_t begin=cao_image_u32(x),entry=cao_image_u32(x+4);
        const uint16_t first=cao_image_u16(x+8),last=cao_image_u16(x+10);
        if(entry){
            if(begin<CAO_IMAGE_HEADER||entry<begin||entry>=CAO_IMAGE_HEADER+code||
               !first||first>last)goto done;
            const uintptr_t address=(uintptr_t)(const void *)(p+entry);
            memcpy(&providers[i].entry,&address,sizeof address);
            const cao_native_provider provider={CAO_NATIVE_ABI_VERSION,(const char*)m,
                (const char*)m+64,first,last,&providers[i],static_invoke,static_release};
            if(cao_native_register(s.runtime,&provider))goto done;
        }else if(begin||first||last)goto done;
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
    if(argc==1){
        ret=cao_image_entry(&s);
        goto done;
    }
    /* The pure compiler core consumes one target selector byte followed by
     * source bytes. Expose that file interface directly, without a shell. */
    const int target=argc==5&&!strcmp(argv[1],"--bootstrap")?bootstrap_target(argv[2]):0;
    if(!target||count||reqs){
        fputs("usage: compiled-cao-core --bootstrap TARGET INPUT.cao NEW_OUTPUT\n",stderr);goto done;
    }
    if(!freopen(argv[3],"rb",stdin)||ungetc(target,stdin)==EOF){
        fputs("cao bootstrap: cannot open input\n",stderr);goto done;
    }
    int fd=OPEN(argv[4],O_CREAT|O_EXCL|O_WRONLY|BINARY,0644);
    if(fd<0){fputs("cao bootstrap: output must not exist\n",stderr);goto done;}
    if(REPLACE_FD(fd,STDOUT_FD)<0){
        CLOSE(fd);remove(argv[4]);
        fputs("cao bootstrap: could not set output\n",stderr);goto done;
    }
    CLOSE(fd);
    s.buffered=1;
    ret=cao_image_entry(&s);
    if(fflush(stdout)||ftell(stdout)!=529920L)ret=1;
#ifndef _WIN32
    if(!ret&&fchmod(STDOUT_FD,0755))ret=1;
#endif
    if(fclose(stdout))ret=1;
    if(ret){remove(argv[4]);fputs("cao bootstrap: compiler did not produce a complete image\n",stderr);}
done:
    cao_tape_close(&s.tape);
    cao_native_close(s.runtime);
    free(s.bindings);
    return ret;
}
