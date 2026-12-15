/* Hosted CVM2 guest runner with UA1 virtual I/O; SPDX-License-Identifier: MIT */
#include "cao-host.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

#define MAX_OPS (4u*1024u*1024u)
#define MAX_SIDE (16u*1024u*1024u)
#define MAX_STEPS UINT64_C(250000000)
#define MAX_CALLS 65536u
enum { HEADER = 12 };
static const uint8_t ua_magic[4]={'C','U',1,0};
static const uint8_t cvm_magic[4]={'C','V','M',2};
/* Mirrors examples/vm/opcodes.tsv byte for byte (CVM2 op 01 through 24). */
static const char *const lowering[] = {
    "+", /* 01 */
    "-", /* 02 */
    ">", /* 03 */
    "<", /* 04 */
    ",", /* 05 */
    ".", /* 06 */
    "[", /* 07 */
    "]", /* 08 */
    "N", /* 09 */
    "Z", /* 0A */
    "++++++++++", /* 0B */
    "----------", /* 0C */
    "++++++++++++++++", /* 0D */
    "----------------", /* 0E */
    "Z-", /* 0F */
    "Z+", /* 10 */
    ">>>>>>>>", /* 11 */
    "<<<<<<<<", /* 12 */
    ">Z>Z<<[->+>+<<]>>[-<<+>>]<<", /* 13 */
    ">>Z<<[->>+<<]>[-<+>]>[-<+>]<<", /* 14 */
    "[->+<]", /* 15 */
    ">[-<+>]<", /* 16 */
    "Z,", /* 17 */
    ".>", /* 18 */
    "NZ", /* 19 */
    "N>", /* 1A */
    ">Z<[->++<]>[-<+>]<", /* 1B */
    ">>Z<[-<+>>+<]>[-<+>]<<", /* 1C */
    ">>Z<[-<->>+<]>[-<+>]<<", /* 1D */
    ">Z<[->-<]>[-<+>]<", /* 1E */
    ".Z", /* 1F */
    "[-<+>]", /* 20 */
    "<<<<<<<<<<<<<<<<", /* 21 */
    ">>>>>>>>>>>>>>>>", /* 22 */
    "Z>>Z<[-<+>>+<]>[-<+>]<<", /* 23 */
    "Z>Z>Z<<", /* 24 */
};
typedef struct { char c; uint32_t jump; } Op;
typedef struct {
    uint8_t *data;
    size_t capacity;
} Side;
typedef struct {
    uint8_t head[HEADER];
    size_t position, demand;
    uint8_t *payload, *reply;
    size_t reply_pos, reply_len;
    uint32_t calls;
    cao_host_call_fn handler;
    void *ctx;
} Host;

static uint16_t load16(const uint8_t *p) {
    return (uint16_t)(p[0]|(uint16_t)p[1]<<8);
}
static uint32_t load32(const uint8_t *p) {
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static void store16(uint8_t *p,uint16_t x) {
    p[0]=(uint8_t)x; p[1]=(uint8_t)(x>>8);
}
static void store32(uint8_t *p,uint32_t x) {
    for(unsigned i=0;i<4;++i) p[i]=(uint8_t)(x>>(8*i));
}
static int fail(int status,const char *message) {
    fprintf(stderr,"cao hosted: %s\n",message); return status;
}
/* Validate complete input before the first guest instruction can have effects. */
static int load(const uint8_t *data,size_t len,Op **ops_out,uint32_t *len_out) {
    if(!data || len<5 || len>MAX_OPS+5 || memcmp(data,cvm_magic,sizeof cvm_magic) ||
       data[len-1]!=0xff) return 1;
    uint32_t n=0,cap=0,links=UINT32_MAX;
    Op *ops=NULL;
    for(size_t k=4;k<len-1;++k) {
        int ch=data[k];
        if(ch<1 || (size_t)ch>sizeof lowering/sizeof *lowering) { free(ops);return 1; }
        for(const char *p=lowering[ch-1];*p;++p) {
            if(n==MAX_OPS) { free(ops);return 1; }
            if(n==cap) {
                cap=cap?cap*2:1024;
                Op *next=realloc(ops,(size_t)cap*sizeof *ops);
                if(!next) { free(ops);return 2; }
                ops=next;
            }
            ops[n]=(Op){*p,UINT32_MAX};
            if(*p=='[') { ops[n].jump=links;links=n; }
            if(*p==']') {
                if(links==UINT32_MAX) { free(ops);return 1; }
                ops[n].jump=links;uint32_t outer=ops[links].jump;ops[links].jump=n;links=outer;
            }
            ++n;
        }
    }
    if(links!=UINT32_MAX) { free(ops);return 1; }
    *ops_out=ops; *len_out=n;return 0;
}
static uint8_t *cell(Side *s,size_t i) {
    if(i>=s->capacity) {
        size_t n=s->capacity?s->capacity:4096;
        while(n<=i) n*=2;
        uint8_t *b=realloc(s->data,n);
        if(!b) return NULL;
        memset(b+s->capacity,0,n-s->capacity);
        s->capacity=n;s->data=b;
    }
    return s->data+i;
}
static int local_call(uint16_t method,const uint8_t *data,size_t n,
                      uint16_t *status,uint8_t **out,size_t *out_n) {
    switch(method) {
    case 1:
        return (n && fwrite(data,1,n,stdout)!=n) || fflush(stdout)!=0 ? 2:0;
    case 2: {
        if(n!=4 || load32(data)>CAO_HOST_MAX_PAYLOAD-2) { *status=2;return 0; }
        size_t limit=load32(data);
        if(!limit) return 0;
        *out=malloc(limit);
        if(!*out) return 2;
        *out_n=fread(*out,1,limit,stdin);
        return ferror(stdin)?2:0;
    }
    default:
        *status=1;return 0;
    }
}
static int complete(Host *h) {
    uint16_t service=load16(h->head+4),method=load16(h->head+6),status=0;
    uint8_t *result=NULL;
    size_t n=0;
    int error=0;
    if(++h->calls>MAX_CALLS) return 1;
    if(!service) error=local_call(method,h->payload,h->demand,&status,&result,&n);
    else if(h->handler) error=h->handler(h->ctx,service,method,h->payload,h->demand,
                                         &status,&result,&n);
    else status=1;
    free(h->payload);h->payload=NULL;
    if(error || n>CAO_HOST_MAX_PAYLOAD-2 || (n && !result)) { free(result);return 2; }
    free(h->reply);
    h->reply=NULL;h->reply_pos=h->reply_len=0;
    uint8_t *new_reply=malloc(HEADER+2+n);
    if(!new_reply) { free(result);return 2; }
    memcpy(new_reply,h->head,8);
    store32(new_reply+8,(uint32_t)n+2);store16(new_reply+HEADER,status);
    if(n) memcpy(new_reply+HEADER+2,result,n);
    free(result);
    h->reply=new_reply;h->reply_len=HEADER+2+n;
    h->position=h->demand=0;
    return 0;
}
static int send_byte(Host *h,uint8_t byte) {
    if(h->reply_pos<h->reply_len) return 1;
    if(h->position<HEADER) {
        if(h->position<sizeof ua_magic && byte!=ua_magic[h->position]) return 1;
        h->head[h->position++]=byte;
        if(h->position<HEADER) return 0;
        h->demand=load32(h->head+8);
        if(h->demand>CAO_HOST_MAX_PAYLOAD) return 1;
        if(!h->demand) return complete(h);
        h->payload=malloc(h->demand);
        return h->payload?0:2;
    }
    h->payload[h->position++-HEADER]=byte;
    return h->position-HEADER==h->demand?complete(h):0;
}

int cao_host_run_bytes(const uint8_t *data,size_t len,cao_host_call_fn handler,void *ctx) {
    Op *ops=NULL; uint32_t n=0;
    int err=load(data,len,&ops,&n);
    if(err) return fail(err,err==1?"invalid hosted CVM2 image":"cannot load bytecode");
#ifdef _WIN32
    if(_setmode(_fileno(stdin),_O_BINARY)==-1 || _setmode(_fileno(stdout),_O_BINARY)==-1) {
        free(ops);return fail(2,"cannot switch stdio to binary mode");
    }
#endif
    Side tape[2]={{NULL,0},{NULL,0}};
    Host h={0};h.handler=handler;h.ctx=ctx;
    int64_t ptr=0;
    uint64_t steps=0;
    const char *why="host call failed";
    for(uint32_t pc=0; pc<n;) {
        if(++steps>MAX_STEPS) { err=1;why="instruction limit exceeded";break; }
        Op o=ops[pc++];
        if(o.c=='>' || o.c=='<') {
            ptr+=o.c=='>'?1:-1;
            if(ptr<=-(int64_t)MAX_SIDE-1 || ptr>=(int64_t)MAX_SIDE) {
                err=1;why="tape limit exceeded";break;
            }
            continue;
        }
        uint8_t *v=cell(&tape[ptr<0],(size_t)(ptr<0?-ptr-1:ptr));
        if(!v) { err=2;why="cannot allocate tape";break; }
        switch(o.c) {
        case '+': ++*v;break;
        case '-': --*v;break;
        case 'Z': *v=0;break;
        case '[': if(!*v) pc=o.jump+1;break;
        case ']': if(*v) pc=o.jump+1;break;
        case ',': if(h.reply_pos<h.reply_len) *v=h.reply[h.reply_pos++];break;
        case '.': err=send_byte(&h,*v);break;
        case 'N': {
            char s[5]; int len=snprintf(s,sizeof s,"%u\n",(unsigned)*v);
            for(int i=0;i<len&&!err;++i) err=send_byte(&h,(uint8_t)s[i]);
            break;
        }
        default: err=2;break;
        }
        if(err) { if(err==1) why="invalid UA1 request, unread reply or call limit exceeded";break; }
    }
    if(!err && h.position) { err=1;why="incomplete UA1 request at guest exit"; }
    free(h.payload);free(h.reply);free(tape[0].data);free(tape[1].data);free(ops);
    return err?fail(err,why):0;
}


int cao_host_run(const char *filename,cao_host_call_fn handler,void *ctx) {
    if(!filename) return fail(2,"invalid bytecode path");
    FILE *f=fopen(filename,"rb");
    if(!f) return fail(2,"cannot open bytecode");
    size_t cap=4096,len=0;
    uint8_t *image=malloc(cap);
    int err=0;
    if(!image) err=2;
    while(!err) {
        size_t got=fread(image+len,1,cap-len,f);
        len+=got;
        if(ferror(f)) { err=2;break; }
        if(len<cap) break;
        if(cap==MAX_OPS+6) { err=1;break; }
        size_t next=cap>=(MAX_OPS+6)/2?MAX_OPS+6:cap*2;
        uint8_t *new_image=realloc(image,next);
        if(!new_image) { err=2;break; }
        image=new_image;cap=next;
    }
    if(fclose(f)!=0 && !err) err=2;
    int rc=err?fail(err,err==1?"hosted CVM2 image limit exceeded":"cannot read bytecode"):
               cao_host_run_bytes(image,len,handler,ctx);
    free(image);
    return rc;
}
