// SPDX-License-Identifier: MIT
// Development reference. Runtime uses the Cao byte emitter.
#define CAO_REPLAY_REFERENCE_LIBRARY
#include "linux-x64-workspace-replay.reference.c"
#ifndef CAO_TARGET_REPLAY
#error "This entry targets Linux ARM64 and RISC-V64"
#endif

static char paths[6][4096], approved[4][4096];
static const char *const tools[]={
    "/cao-workspace-build","/cao-workspace-replay","/compiler",
    "/cao-workspace-integrity","/cao-workspace-range","/cao-prel-link-trio"
};
static const char *const locks[]={"/cao.resolved","/app.cbl3","/stdlib.cbl3","/provider.cbl3"};

#if defined(__aarch64__)
#define SDK_PREFIX "/linux-arm64-"
#else
#define SDK_PREFIX "/linux-riscv64-"
#endif

struct sdk_part { const char *source,*output; };
static const struct sdk_part suite[]={
    {SDK_PREFIX "sdk-rebuild.cao","/cao-sdk-rebuild"},
    {SDK_PREFIX "workspace-replay.cao","/cao-workspace-replay"},
    {SDK_PREFIX "workspace-build.cao","/cao-workspace-build"},
    {SDK_PREFIX "workspace-integrity.cao","/cao-workspace-integrity"},
    {SDK_PREFIX "workspace-range.cao","/cao-workspace-range"},
    {SDK_PREFIX "trio.cao","/cao-prel-link-trio"},
    {SDK_PREFIX "workspace-registry.cao","/cao-workspace-registry"},
    {SDK_PREFIX "workspace-solve.cao","/cao-workspace-solve"},
    {SDK_PREFIX "workspace-sdk.cao","/cao-workspace-sdk"},
    {SDK_PREFIX "package-pack.cao","/cao-package-pack"}
};
static char suite_in[4096],suite_runtime[4096],suite_out[4096];

static long rebuild_suite(char **a) {
    // Previous SDK, repository root, and absent destination are explicit.
    struct statx st;
    if(!join(paths[0],a[2],"/compiler")||!target_helper(paths[0])||
       !join(paths[1],a[2],"/cao-sdk-rebuild")||!target_helper(paths[1])||
       sc(__NR_statx,AT_FDCWD,(long)a[4],AT_SYMLINK_NOFOLLOW,STATX_TYPE,(long)&st)!=-2||
       !join(suite_in,a[3],"/source/compiler.cao")||
       !join(suite_runtime,a[3],"/source/runtime")||!set_stage(a[4]))return 1;
    int ok=0;
    if(!join(suite_out,stage,"/compiler"))goto cleanup;
    char *compile[]={paths[0],suite_in,suite_out,0};
    if(!child(compile,-1)||!target_helper(suite_out))goto cleanup;
    for(unsigned i=0;i<sizeof suite/sizeof suite[0];i++){
        if(!join(suite_in,suite_runtime,suite[i].source)||
           !join(suite_out,stage,suite[i].output))goto cleanup;
        char *cmd[7];unsigned n=0;
        cmd[n++]=paths[1];
        if(runner){cmd[n++]="--runner";cmd[n++]=runner;}
        cmd[n++]="--emit-native";cmd[n++]=suite_in;cmd[n++]=suite_out;cmd[n]=0;
        if(!child(cmd,-1)||!target_helper(suite_out))goto cleanup;
    }
    ok=sc(__NR_renameat2,AT_FDCWD,(long)stage,AT_FDCWD,(long)a[4],1)==0;
cleanup:
    if(!ok){
        if(join(suite_out,stage,"/compiler"))REMOVE_FILE(suite_out);
        for(unsigned i=0;i<sizeof suite/sizeof suite[0];i++)
            if(join(suite_out,stage,suite[i].output))REMOVE_FILE(suite_out);
        REMOVE_DIR(stage);
    }
    return !ok;
}

static long package_entry(long argc,char **a,int mode){
    if(mode==0&&argc!=6)return 1;
    if(mode==1&&argc!=7)return 1;
    if(mode>=2){
        int first=mode==2?4:5;
        if(argc<first+3||(argc-first)%3)return 1;
    }
    if(a[2][0]!='/'||!join(paths[0],a[2],"/cao-package-pack")||!target_helper(paths[0]))return 1;
    if((unsigned long)argc>~0UL/sizeof(char*)-4)return 1;
    char **args=role_alloc(((unsigned long)argc+4)*sizeof(char*));
    if(!args)return 1;
    unsigned long n=0;
    if(runner)args[n++]=runner;
    args[n++]=paths[0];
    if(runner){args[n++]="--runner";args[n++]=runner;}
    if(mode==1)args[n++]="--install";
    if(mode==2)args[n++]="--registry";
    if(mode==3)args[n++]="--registry-build";
    for(long i=2;i<argc;i++)args[n++]=a[i];
    args[n]=0;
    S(execve,args[0],args,clean_env);
    return 1;
}

__attribute__((used,noinline)) static long sdk_entry(long argc,char **a) {
    if(argc>=3&&eq(a[1],"--runner")){
        if(a[2][0]!='/')return 1;
        runner=a[2];a+=2;argc-=2;
    }
    if(argc<2)return 1;
    if(eq(a[1],"--pack"))return package_entry(argc,a,0);
    if(eq(a[1],"--install"))return package_entry(argc,a,1);
    if(eq(a[1],"--registry"))return package_entry(argc,a,2);
    if(eq(a[1],"--registry-build"))return package_entry(argc,a,3);
    if(eq(a[1],"--rebuild")) {
        if(argc!=5)return 1;
        for(int i=2;i<argc;i++)if(a[i][0]!='/')return 1;
        return rebuild_suite(a);
    }
    int source=eq(a[1],"--source"), fresh=eq(a[1],"--fresh"), replay=eq(a[1],"--replay");
    int resolve=eq(a[1],"--resolve"), source_locked=eq(a[1],"--source-locked"),
        build_locked=eq(a[1],"--build-locked");
    if(!source&&!fresh&&!replay&&!resolve&&!source_locked&&!build_locked)return 1;
    if(argc!=(build_locked?8:((source||resolve)?6:7)))return 1;
    for(int i=2;i<argc;i++)if(a[i][0]!='/')return 1;
    int need_range=source||fresh||resolve;
    int need_link=fresh||replay||build_locked;
    for(int i=0;i<6;i++) {
        if((i==4&&!need_range)||(i==5&&!need_link)||(resolve&&(i==0||i==2)))continue;
        if(!join(paths[i],a[2],tools[i])||!target_helper(paths[i]))return 1;
    }
    char *args[20];
    int n=0;
    if(runner)args[n++]=runner;
    args[n++]=paths[resolve?4:0];
    if(runner){args[n++]="--runner";args[n++]=runner;}
    if(!resolve)
        args[n++]=source?"--range":fresh?"--objects-fresh":
            source_locked?"--locked":build_locked?"--objects-author":"--objects";
    args[n++]=paths[1];
    if(!resolve)args[n++]=paths[2];
    args[n++]=paths[3];args[n++]=a[3];args[n++]=a[4];
    if(source)args[n++]=paths[4];
    else if(fresh){
        args[n++]=paths[4];args[n++]=paths[5];args[n++]=a[5];
    } else if(!resolve){
        if(!join(approved[0],a[5],locks[0]))return 1;
        args[n++]=approved[0];
        if(!source_locked)args[n++]=paths[5];
        if(build_locked)args[n++]=a[6];
        if(replay)for(int i=1;i<4;i++){
            if(!join(approved[i],a[5],locks[i]))return 1;
            args[n++]=approved[i];
        }
    }
    args[n++]=a[argc-1];args[n]=0;
    S(execve,args[0],args,clean_env);
    return 1;
}

#if defined(__aarch64__)
__asm__(".text\n.globl _start\n_start:\nldr x0,[sp]\nadd x1,sp,#8\nbl sdk_entry\nmov x8,#93\nsvc #0\n");
#elif defined(__riscv)
__asm__(".text\n.globl _start\n_start:\nld a0,0(sp)\naddi a1,sp,8\ncall sdk_entry\nli a7,93\necall\n");
#endif
