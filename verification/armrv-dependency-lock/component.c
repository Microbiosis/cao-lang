// SPDX-License-Identifier: MIT
// Test the actual approved-lock copy + role parser, without a linker or compiler.
// Alternate entry point leaves the production dispatcher unchanged.
#include "../../source/runtime/linux-armrv-workspace-build.reference.c"
__attribute__((used,noinline)) static long component(long argc,char **a){
    if(argc!=4||!join(object_workspace,a[1],"")||!join(res_lock,a[3],""))return 1;
    int copied=copy_approved_lock(a[2]);
    int ok=copied&&ordered_roles();
    if(!ok){if(copied)REMOVE_FILE(res_lock);return 1;}
    unsigned count=ordered_count;
    return !write_full(1,&count,sizeof count);
}
#if defined(__aarch64__)
__asm__(".text\n.globl component_start\ncomponent_start:\nldr x0,[sp]\nadd x1,sp,#8\nbl component\nmov x8,#93\nsvc #0\n");
#elif defined(__riscv)
__asm__(".text\n.globl component_start\ncomponent_start:\nld a0,0(sp)\naddi a1,sp,8\ncall component\nli a7,93\necall\n");
#endif
