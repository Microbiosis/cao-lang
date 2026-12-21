// SPDX-License-Identifier: MIT
// Development reference. The runtime is rebuilt from its Cao byte emitter.
#define CAO_REPLAY_REFERENCE_LIBRARY
#include "linux-x64-workspace-replay.reference.c"
#ifndef CAO_TARGET_REPLAY
#error "Use Linux ARM64 or RISC-V64"
#endif

static char src[2*1024*1024+1], code[65536], emit_src[4096], emit_exe[4096],
            part[4096], result[4096], expected[800], received[801];
static const char *const op[]={"草·","草艹","曹·","操·","曹草","操草","·艹"};
static const int length[]={5,6,5,5,6,6,5}, delta[]={1,-1,10,-10,16,-16};

static int add_token(int *used,int token) {
    if(*used>(int)sizeof code-length[token])return 0;
    for(int j=0;j<length[token];j++)code[(*used)++]=op[token][j];
    return 1;
}

static int chunk(char *compiler,int fd,int used,int outputs) {
    int tmp=create(emit_src);
    if(tmp<0)return 0;
    int ok=write_full(tmp,code,used);
    if(S(close,tmp,0,0)!=0||!ok)return 0;
    char *compile[]={compiler,emit_src,emit_exe,0};
    if(!child(compile,-1))return 0;
    tmp=create(part);
    if(tmp<0)return 0;
    char *run[]={emit_exe,0};
    ok=child(run,tmp);
    if(S(close,tmp,0,0)!=0||!ok)return 0;
    tmp=regular(AT_FDCWD,part);
    if(tmp<0)return 0;
    int n=f_read(tmp,received,sizeof received);
    S(close,tmp,0,0);
    return n==outputs&&same(received,expected,outputs)&&write_full(fd,received,outputs)&&
        REMOVE_FILE(part)==0&&REMOVE_FILE(emit_exe)==0&&REMOVE_FILE(emit_src)==0;
}

__attribute__((used,noinline)) static long rebuild_entry(long argc,char **a) {
    if(argc>=3&&eq(a[1],"--runner")) {
        if(a[2][0]!='/')return 1;
        runner=a[2];a+=2;argc-=2;
    }
    if(argc!=4 || a[2][0]!='/' || a[3][0]!='/')return 1;
    int direct=eq(a[1],"--emit-native");
    if(!direct&&(a[1][0]!='/'||!target_helper(a[1])))return 1;
    struct statx st;
    if(sc(__NR_statx,AT_FDCWD,(long)a[3],AT_SYMLINK_NOFOLLOW,STATX_TYPE,(long)&st)!=-2)return 1;
    int input=regular(AT_FDCWD,a[2]);
    if(input<0)return 1;
    int len=f_read(input,src,sizeof src);
    S(close,input,0,0);
    if(len<=0||len==(int)sizeof src||!set_stage(a[3]))return 1;
    int fd=-1, used=0, outputs=0, current=0, total=0, pending=0, ok=0;
    if(!join(emit_src,stage,"/emit.cao")||!join(emit_exe,stage,"/emit")||
       !join(part,stage,"/out")||!join(result,stage,"/candidate"))goto cleanup;
    fd=create(result);
    if(fd<0)goto cleanup;
    for(int at=0;at<len;){
        char ch=src[at];
        if(ch==' '||ch=='\r'||ch=='\n'||ch=='\t'){at++;continue;}
        int t=0;
        for(;t<7;t++)if(len-at>=length[t]&&same(src+at,op[t],length[t]))break;
        if(t==7||(!direct&&!add_token(&used,t)))goto cleanup;
        at+=length[t];
        pending=t!=6;
        if(t<6) current=(current+delta[t]+256)&255;
        else{
            if(total==65535)goto cleanup;
            total++;
            expected[outputs++]=(char)current;
            if(outputs==(int)sizeof expected){
                if(!(direct?write_full(fd,expected,outputs):chunk(a[1],fd,used,outputs)))goto cleanup;
                used=outputs=0;
                if(!direct){
                    for(int j=0;j<current/16;j++)if(!add_token(&used,4))goto cleanup;
                    for(int j=0;j<current%16;j++)if(!add_token(&used,0))goto cleanup;
                }
            }
        }
    }
    if(pending||total<64||(outputs&&!(direct?write_full(fd,expected,outputs):chunk(a[1],fd,used,outputs))))goto cleanup;
    if(S(fchmod,fd,0755,0)!=0)goto cleanup;
    if(S(close,fd,0,0)!=0){fd=-1;goto cleanup;}
    fd=-1;
    if(!target_helper(result))goto cleanup;
    ok=sc(__NR_renameat2,AT_FDCWD,(long)result,AT_FDCWD,(long)a[3],1)==0;
cleanup:
    if(fd>=0)S(close,fd,0,0);
    if(*emit_src)REMOVE_FILE(emit_src);
    if(*emit_exe)REMOVE_FILE(emit_exe);
    if(*part)REMOVE_FILE(part);
    if(*result)REMOVE_FILE(result);
    REMOVE_DIR(stage);
    return !ok;
}
#if defined(__aarch64__)
__asm__(".text\n.globl _start\n_start:\nldr x0,[sp]\nadd x1,sp,#8\nbl rebuild_entry\nmov x8,#93\nsvc #0\n");
#elif defined(__riscv)
__asm__(".text\n.globl _start\n_start:\nld a0,0(sp)\naddi a1,sp,8\ncall rebuild_entry\nli a7,93\necall\n");
#endif
