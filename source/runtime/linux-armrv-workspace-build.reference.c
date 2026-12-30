// SPDX-License-Identifier: MIT
// Instruction-level development reference. Distribution runs the Cao ELF emitters.
#define CAO_ROLE_VECTOR_TOOL
#define CAO_REPLAY_REFERENCE_LIBRARY
#include "linux-x64-workspace-replay.reference.c"
#ifndef CAO_TARGET_REPLAY
#error "This driver targets Linux ARM64 and RISC-V64"
#endif

static char res[4096], res_lock[4096], res_plan[4096], res_csp[4096], res_app[4096], res_record[3][4096];

static int copy_approved_lock(const char *from) {
    unsigned long len=0;
    char *data=read_dependency_lock(AT_FDCWD,from,&len);
    if(!data)return 0;
    int dst=create(res_lock);
    int ok=dst>=0&&write_full(dst,data,len);
    S(munmap,data,len+1,0);
    if(dst>=0&&S(close,dst,0,0)!=0)ok=0;
    return ok;
}

static unsigned ordered_count;
static void clean_bundle(void) {
    /* The plan is private and complete if its atomic publication succeeded.
       Read its actual CSP1 row count even if role parsing failed afterwards. */
    unsigned count=ordered_count?ordered_count:128;
    int fd=regular(AT_FDCWD,res_csp);
    if(fd>=0){
        struct statx st;
        if(sc(__NR_statx,fd,(long)"",AT_EMPTY_PATH,STATX_SIZE,(long)&st)>=0&&
           (st.stx_mask&STATX_SIZE)&&st.stx_size>=5&&
           (st.stx_size-5)%65==0&&(st.stx_size-5)/65<=CAO_ARM_RV_PLAN_NAMES)
            count=(unsigned)((st.stx_size-5)/65);
        S(close,fd,0,0);
    }
    for(unsigned k=0;k<count;k++){
        char name[]="/000.cao";
        number_name(name+1,k);
        if(join(snap,res_plan,name))REMOVE_FILE(snap);
    }
    for(unsigned i=0;i<3;i++)if(*res_record[i])REMOVE_FILE(res_record[i]);
    REMOVE_FILE(res_csp);
    REMOVE_DIR(res_plan);
    REMOVE_FILE(res_lock);
    REMOVE_FILE(res_app);
    REMOVE_DIR(res);
}

// Calling an explicitly supplied QEMU requires forwarding it to the replay
// process too, so any child helper is launched in the same architecture.
static int run_replay(char *const args[]) {
    if(!runner)return child(args,-1);
    char *wrapped[10]={args[0],"--runner",runner};
    unsigned i=1;
    for(;i<8;i++)if(!(wrapped[i+2]=args[i]))break;
    if(i==8)return 0;
    return child(wrapped,-1);
}

#include "linux-armrv-workspace-objects.reference.h"

__attribute__((used,noinline)) static long build_entry(long argc,char **a) {
    if(argc>=3&&eq(a[1],"--runner")) {
        if(a[2][0]!='/')return 1;
        runner=a[2];a+=2;argc-=2;
    }
    if(argc<2)return 1;
    int locked=eq(a[1],"--locked");
    int ranged=eq(a[1],"--range");
    int fresh=eq(a[1],"--objects-fresh");
    int author=fresh||eq(a[1],"--objects-author");
    int objects=author||eq(a[1],"--objects");
    if(!locked&&!ranged&&!objects&&!eq(a[1],"--exact"))return 1;
    int end=objects?(author?10:12):((locked||ranged)?8:7);
    if(argc!=end+1)return 1;
    for(int i=2;i<=end;i++)if(a[i][0]!='/')return 1;
    for(int i=2;i<=4;i++)if(!target_helper(a[i]))return 1;
    if((objects&&!target_helper(a[8]))||(fresh&&!target_helper(a[7])))return 1;
    if(!objects){
        char header[23];int in=regular(AT_FDCWD,a[6]);
        if(in<0)return 1;
        int n=f_read(in,header,sizeof header);S(close,in,0,0);
        if(n>=22&&same(header,"CAO-OBJECT-WORKSPACE\t1",22))return 1;
    }
    if(!set_stage(a[end]))return 1;
    int ok=0;
    if(!join(res,stage,"/build")||!join(res_lock,res,"/cao.resolved")||
       !join(res_plan,res,"/plan")||!join(res_csp,res_plan,"/build.csp")||
       !join(res_app,res,"/app"))goto done;
    if(objects) {
        if(!fresh&&(S(mkdirat,AT_FDCWD,res,0700)!=0||!copy_approved_lock(a[7])))goto cleanup;
        if(!link_objects(a,author,fresh))goto cleanup;
    } else if(locked) {
        if(S(mkdirat,AT_FDCWD,res,0700)!=0||!copy_approved_lock(a[7]))goto cleanup;
        char *cmd[]={a[2],"--locked",a[4],a[5],a[6],res_lock,res_plan,0};
        if(!run_replay(cmd))goto cleanup;
    } else if(ranged) {
        char *cmd[]={a[7],a[2],a[4],a[5],a[6],res,0};
        if(!run_replay(cmd))goto cleanup;
    } else {
        char *cmd[]={a[2],"--lock-exact",a[4],a[5],a[6],res,0};
        if(!run_replay(cmd))goto cleanup;
    }
    int lock_fd=regular(AT_FDCWD,res_lock);
    if(lock_fd<0)goto cleanup;
    S(close,lock_fd,0,0);
    char *compile[]={a[2],a[3],a[4],res_csp,res_plan,res_app,0};
    if((!objects&&!run_replay(compile))||!target_helper(res_app))goto cleanup;
    struct statx st;
    if(sc(__NR_statx,AT_FDCWD,(long)res_app,AT_SYMLINK_NOFOLLOW,
          STATX_TYPE|STATX_MODE|STATX_SIZE,(long)&st)<0 ||
       (st.stx_mask&(STATX_TYPE|STATX_MODE|STATX_SIZE))!=(STATX_TYPE|STATX_MODE|STATX_SIZE) ||
       (st.stx_mode&S_IFMT)!=S_IFREG || !(st.stx_mode&S_IXUSR) || !st.stx_size)goto cleanup;
    if(objects)clean_object_stage();
    ok=sc(__NR_renameat2,AT_FDCWD,(long)res,AT_FDCWD,(long)a[end],1)==0;
cleanup:
    if(!ok)clean_bundle();
    if(objects)clean_object_stage();
done:
    REMOVE_DIR(stage);
    return !ok;
}
#if defined(__aarch64__)
__asm__(".text\n.globl _start\n_start:\nldr x0,[sp]\nadd x1,sp,#8\nbl build_entry\nmov x8,#93\nsvc #0\n");
#elif defined(__riscv)
__asm__(".text\n.globl _start\n_start:\nld a0,0(sp)\naddi a1,sp,8\ncall build_entry\nli a7,93\necall\n");
#endif
