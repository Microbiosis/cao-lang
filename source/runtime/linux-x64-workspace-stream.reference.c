// SPDX-License-Identifier: MIT
// Development reference for the native Cao source emitter compiler.
// Rebuild runs the source-built helper and matching Cao compiler only.
#define CAO_REPLAY_REFERENCE_LIBRARY
#include "linux-x64-workspace-replay.reference.c"
#ifdef CAO_TARGET_REPLAY
#error "This workspace coordinator targets x86-64"
#endif

/* Chunk size bounds the IR of each compiler invocation, not the total input.
   The source consists of ordinary Cao scalar-delta/output instructions. */
enum { CHUNK=8192, CODE_BYTES=CHUNK*(8*6+5+9*6+5) };
static unsigned char expected[CHUNK],received[CHUNK+1];
static char token[6],source_code[CODE_BYTES],emit_src[4096],emit_exe[4096],part[4096],result[4096];
static const char *const ops[]={"草·","草艹","曹·","操·","曹草","操草","·艹"};
static const unsigned lengths[]={5,6,5,5,6,6,5};
static const int delta[]={1,-1,10,-10,16,-16};

static int x64_elf(const char *p){
    int fd=regular(AT_FDCWD,p);char h[20];
    if(fd<0)return 0;
    int n=f_read(fd,h,sizeof h);S(close,fd,0,0);
    return n==sizeof h&&same(h,"\177ELF\2\1\1",7)&&(h[16]==2||h[16]==3)&&!h[17]&&h[18]==62&&!h[19];
}
static int put_op(unsigned *used,unsigned op){
    if(*used>CODE_BYTES-lengths[op])return 0;
    for(unsigned i=0;i<lengths[op];i++)source_code[(*used)++]=ops[op][i];
    return 1;
}
static int compile_chunk(char *compiler,int fd,unsigned count){
    unsigned used=0;int current=0;
    for(unsigned i=0;i<count;i++){
        int d=((expected[i]-current+128+256)%256)-128;
        unsigned plus=d>=0;unsigned n=plus?d:-d;
        while(n>=16){if(!put_op(&used,plus?4:5))return 0;n-=16;}
        if(n>=10){if(!put_op(&used,plus?2:3))return 0;n-=10;}
        while(n--){if(!put_op(&used,plus?0:1))return 0;}
        if(!put_op(&used,6))return 0;
        current=expected[i];
    }
    int tmp=create(emit_src);if(tmp<0)return 0;
    int ok=write_full(tmp,source_code,used);
    if(S(close,tmp,0,0)!=0||!ok)return 0;
    char *compile[]={compiler,emit_src,emit_exe,0};
    if(!child(compile,-1)||!x64_elf(emit_exe))return 0;
    tmp=create(part);if(tmp<0)return 0;
    char *run[]={emit_exe,0};
    ok=child(run,tmp);
    if(S(close,tmp,0,0)!=0||!ok)return 0;
    tmp=regular(AT_FDCWD,part);if(tmp<0)return 0;
    int n=f_read(tmp,received,sizeof received);S(close,tmp,0,0);
    return n==(int)count&&same((char*)received,(char*)expected,count)&&
        write_full(fd,received,count)&&REMOVE_FILE(part)==0&&
        REMOVE_FILE(emit_exe)==0&&REMOVE_FILE(emit_src)==0;
}
__attribute__((used,noinline)) static long stream_main(long argc,char **a){
    if(argc!=4||a[1][0]!='/'||a[2][0]!='/'||a[3][0]!='/'||!x64_elf(a[1]))return 1;
    struct stat st;
    if(S(lstat,a[3],&st,0)!=-2)return 1;
    int input=regular(AT_FDCWD,a[2]);
    if(input<0)return 1;
    if(!set_stage(a[3])){S(close,input,0,0);return 1;}
    int fd=-1,ok=0,current=0,pending=0;unsigned tlen=0,count=0;
    unsigned long total=0;
    if(!join(emit_src,stage,"/emit.cao")||!join(emit_exe,stage,"/emit")||
       !join(part,stage,"/out")||!join(result,stage,"/candidate"))goto cleanup;
    fd=create(result);if(fd<0)goto cleanup;
    for(;;){
        int got=f_read(input,bytes,sizeof bytes);
        if(got<0)goto cleanup;
        if(!got)break;
        for(int j=0;j<got;j++){
            char c=bytes[j];
            if(!tlen&&(c==' '||c=='\r'||c=='\n'||c=='\t'))continue;
            if(tlen==sizeof token)goto cleanup;
            token[tlen++]=c;
            unsigned match=7,prefix=0;
            for(unsigned t=0;t<7;t++)if(tlen<=lengths[t]&&same(token,ops[t],tlen)){
                prefix=1;if(tlen==lengths[t])match=t;
            }
            if(!prefix)goto cleanup;
            if(match==7)continue;
            tlen=0;pending=match!=6;
            if(match<6)current=(current+delta[match]+256)&255;
            else{
                if(total==~0UL)goto cleanup;
                total++;expected[count++]=(unsigned char)current;
                if(count==CHUNK){
                    if(!compile_chunk(a[1],fd,count))goto cleanup;
                    count=0;
                }
            }
        }
    }
    if(tlen||pending||total<64||(count&&!compile_chunk(a[1],fd,count)))goto cleanup;
    if(S(fchmod,fd,0755,0)!=0)goto cleanup;
    if(S(close,fd,0,0)!=0){fd=-1;goto cleanup;}
    fd=-1;
    if(!x64_elf(result))goto cleanup;
    ok=sc(__NR_renameat2,AT_FDCWD,(long)result,AT_FDCWD,(long)a[3],1)==0;
cleanup:
    S(close,input,0,0);
    if(fd>=0)S(close,fd,0,0);
    if(*emit_src)REMOVE_FILE(emit_src);
    if(*emit_exe)REMOVE_FILE(emit_exe);
    if(*part)REMOVE_FILE(part);
    if(*result)REMOVE_FILE(result);
    REMOVE_DIR(stage);
    return !ok;
}
__asm__(".text\n.globl _start\n_start:\nmov (%rsp),%rdi\nlea 8(%rsp),%rsi\nand $-16,%rsp\ncall stream_main\nmov %rax,%rdi\nmov $60,%eax\nsyscall\n.section .note.GNU-stack,\"\",@progbits\n.previous\n");
