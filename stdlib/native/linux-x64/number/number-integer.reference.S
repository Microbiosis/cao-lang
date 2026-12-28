/* SPDX-License-Identifier: MIT
 * System V AMD64 integer ABI: EDI/ESI low16 inputs; RAX result/status/remainder.
 * Developer-readable machine-code reference for the Cao object emitter.
 */
.text
.macro begin name
.p2align 4
.globl cao_number_\name
.type cao_number_\name,@function
cao_number_\name:
    movzwl %di,%r10d
    movzwl %si,%r11d
    movl %r10d,%eax
.endm
.macro done name
    movzwl %ax,%eax
    ret
1:  movl %r10d,%eax
    orl $0x60000,%eax
    ret
.size cao_number_\name,.-cao_number_\name
.endm
begin uadd
    addl %r11d,%eax
    cmpl $65535,%eax
    ja 1f
done uadd
begin usub
    subl %r11d,%eax
    jb 1f
done usub
begin umul
    imull %r11d,%eax
    cmpl $65535,%eax
    ja 1f
done umul
.macro signed_binary name,op
begin \name
    movswl %ax,%eax
    movswl %si,%r11d
    \op %r11d,%eax
    movswl %ax,%r8d
    cmpl %r8d,%eax
    jne 1f
done \name
.endm
signed_binary sadd,addl
signed_binary ssub,subl
signed_binary smul,imull
begin sneg
    movswl %ax,%eax
    negl %eax
    cmpl $32767,%eax
    jg 1f
done sneg
begin sabs
    movswl %ax,%eax
    testl %eax,%eax
    jns 2f
    negl %eax
2:  cmpl $32767,%eax
    jg 1f
done sabs
.macro cmp_method name,sign
begin \name
.if \sign
    movswl %ax,%eax
    movswl %si,%r11d
.endif
    cmpl %r11d,%eax
    .if \sign
    setg %cl
    setl %dl
    .else
    seta %cl
    setb %dl
    .endif
    movzbl %cl,%eax
    movzbl %dl,%edx
    subl %edx,%eax
done \name
.endm
cmp_method ucmp,0
cmp_method scmp,1
begin udivmod
    testl %r11d,%r11d
    jz 1f
    xorl %edx,%edx
    divl %r11d
    jmp 2f
2:  movzwl %ax,%eax
    movzwl %dx,%edx
    shlq $32,%rdx
    orq %rdx,%rax
    ret
1:  movl %r10d,%eax
    orl $0x60000,%eax
    ret
.size cao_number_udivmod,.-cao_number_udivmod
begin sdivmod
    movswl %ax,%eax
    movswl %si,%r11d
    testl %r11d,%r11d
    jz 1f
    cltd
    idivl %r11d
    cmpl $32767,%eax
    jg 1f
    movzwl %ax,%eax
    movzwl %dx,%edx
    shlq $32,%rdx
    orq %rdx,%rax
    ret
1:  movl %r10d,%eax
    orl $0x60000,%eax
    ret
.size cao_number_sdivmod,.-cao_number_sdivmod
begin ugcd
2:  testl %r11d,%r11d
    jz 3f
    xorl %edx,%edx
    divl %r11d
    movl %r11d,%eax
    movl %edx,%r11d
    jmp 2b
3:
done ugcd
begin uisqrt
    xorl %eax,%eax
    movl $128,%r8d
2:  leal (%eax,%r8d),%ecx
    movl %ecx,%edx
    imull %edx,%edx
    cmpl %r10d,%edx
    cmovbel %ecx,%eax
    shrl $1,%r8d
    jnz 2b
done uisqrt

begin uand
    andl %r11d,%eax
done uand
begin uor
    orl %r11d,%eax
done uor
begin uxor
    xorl %r11d,%eax
done uxor

begin unot
    notl %eax
done unot
begin ushiftl
    cmpl $15,%r11d
    ja 1f
    movl %r11d,%ecx
    shll %cl,%eax
done ushiftl
begin ushiftr
    cmpl $15,%r11d
    ja 1f
    movl %r11d,%ecx
    shrl %cl,%eax
done ushiftr
begin sshiftr
    cmpl $15,%r11d
    ja 1f
    movl %r11d,%ecx
    movswl %ax,%eax
    sarl %cl,%eax
done sshiftr
begin upopcount
    xorl %ecx,%ecx
2:  testl %eax,%eax
    jz 3f
    leal -1(%eax),%edx
    andl %edx,%eax
    incl %ecx
    jmp 2b
3:  movl %ecx,%eax
done upopcount

begin uclz
    movl $16,%eax
    testl %r10d,%r10d
    jz 2f
    bsrl %r10d,%ecx
    movl $15,%eax
    subl %ecx,%eax
2:
done uclz
begin uctz
    movl $16,%eax
    testl %r10d,%r10d
    jz 2f
    bsfl %r10d,%eax
2:
done uctz

begin urotl
    movl %r11d,%ecx
    rolw %cl,%ax
done urotl
begin urotr
    movl %r11d,%ecx
    rorw %cl,%ax
done urotr

begin umin
    cmpl %r11d,%eax
    cmoval %r11d,%eax
done umin
begin umax
    cmpl %r11d,%eax
    cmovbl %r11d,%eax
done umax
begin smin
    movswl %ax,%eax
    movswl %r11w,%r11d
    cmpl %r11d,%eax
    cmovgl %r11d,%eax
done smin
begin smax
    movswl %ax,%eax
    movswl %r11w,%r11d
    cmpl %r11d,%eax
    cmovll %r11d,%eax
done smax
