// SPDX-License-Identifier: MIT
// Isolate the actual production transfer_source routine for boundary tests.
// This is a component test, not an executable workspace acceptance.
#define CAO_ROLE_VECTOR_TOOL
#define CAO_REPLAY_REFERENCE_LIBRARY
#include "../../source/runtime/linux-x64-workspace-replay.reference.c"
static char res[4096],res_lock[4096],res_plan[4096],res_csp[4096],res_app[4096],res_record[3][4096];
static unsigned ordered_count;
static int run_replay(char *const args[]){(void)args;return 0;}
#include "../../source/runtime/linux-armrv-workspace-objects.reference.h"
__attribute__((used,noinline)) static long component(long argc,char **a){
    if(argc!=3)return 1;
    unsigned count=0;
    for(char *p=a[1];*p;p++){
        if(*p<'0'||*p>'9'||count>CAO_ARM_RV_PLAN_NAMES)return 1;
        count=count*10+*p-'0';
    }
    if(!count||count>CAO_ARM_RV_PLAN_NAMES-2)return 1;
    emit_source_len=bundle_source_cap=8+68*count;
    bundle_source=role_alloc(bundle_source_cap);
    if(!bundle_source)return 1;
    for(unsigned i=0;i<bundle_source_cap;i++)bundle_source[i]=(char)(i*37u+i/19u);
    role_source_path[0]=0;
    int fd=eq(a[2],"--author")?-1:regular(AT_FDCWD,a[2]);
    if(fd<0&&!eq(a[2],"--author"))return 1;
    int ok=transfer_source(fd,1);
    if(fd>=0){if(ok)ok=exact_eof(fd);S(close,fd,0,0);}
    return !ok;
}
#if defined(__aarch64__)
__asm__(".text\n.globl _start\n_start:\nldr x0,[sp]\nadd x1,sp,#8\nbl component\nmov x8,#93\nsvc #0\n");
#elif defined(__riscv)
__asm__(".text\n.globl _start\n_start:\nld a0,0(sp)\naddi a1,sp,8\ncall component\nli a7,93\necall\n");
#endif
