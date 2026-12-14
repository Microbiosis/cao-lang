.text
// ELF maps this code RX at 0x10100. The program begins at 0x11000.
// Permanent guest state: x19 pointer, x20 base, x21 byte length.
entry:
 mov x29,#0
 bl choose_files
 mov x21,#65536
 mov x1,x21
 bl alloc
 mov x20,x0
 add x19,x20,x21,lsr #1
 b prepare_loops
alloc:
 mov x0,#0
 mov x2,#3
 mov x3,#34
 mov x4,#-1
 mov x5,#0
 mov x8,#222
 svc #0
 cmn x0,#4095
 b.cs error
 ret
error:
 b failure
.org 0x100
check:
 cmp x19,x20
 b.lo grow_left
 add x9,x20,x21
 cmp x19,x9
 b.hs grow_right
 ret
grow_left:
 mov x24,x21
 b grow
grow_right:
 mov x24,#0
grow:
 mov x25,x30
 lsl x1,x21,#1
 cmp x1,x21
 b.ls error
 bl alloc
 mov x26,x0
 add x10,x26,x24
 mov x9,x20
 add x11,x20,x21
1:
 ldr x12,[x9],#8
 str x12,[x10],#8
 cmp x9,x11
 b.lo 1b
 sub x23,x19,x20
 add x23,x23,x24
 mov x0,x20
 mov x1,x21
 mov x8,#215
 svc #0
 mov x20,x26
 lsl x21,x21,#1
 add x19,x20,x23
 mov x30,x25
 ret
.org 0x200
input:
 b buf_input
.org 0x280
output:
 b buf_output
.org 0x300
decimal:
 mov x13,x30
 bl flush
 mov x30,x13
 sub sp,sp,#16
 add x1,sp,#15
 mov w9,#10
 strb w9,[x1]
 ldrb w10,[x19]
1:
 udiv w11,w10,w9
 msub w12,w11,w9,w10
 add w12,w12,#48
 strb w12,[x1,#-1]!
 mov w10,w11
 cbnz w10,1b
 add x2,sp,#16
 sub x2,x2,x1
 ldr w0,[x29,#8]
 mov x8,#64
 svc #0
 add sp,sp,#16
 cmp x0,x2
 b.ne error
 ret
.org 0x380
open:
 ldrb w9,[x19]
 cbnz w9,stay
 b jump
.org 0x3c0
close:
 ldrb w9,[x19]
 cbz w9,stay
jump:
 sub x9,x30,#12
 sub x9,x9,x27
 lsr x9,x9,#1
 ldr x9,[x22,x9]
 br x9
stay:
 ret
.org 0x440
prepare_loops:
 // Set up a separate RW relocation table. The ELF code segment stays RX.
 mov x1,#262144
 bl alloc
 mov x22,x0
 adr x27,code_start
 mov x9,x27
 add x15,x27,#128,lsl#12
 mov x28,sp
 movz w11,#0x9010
 movk w11,#0xd280,lsl#16
 movz w12,#0x9810
 movk w12,#0xd280,lsl#16
 movz w13,#0xe010
 movk w13,#0xd280,lsl#16
1:
 cmp x9,x15
 b.hs error
 ldr w14,[x9]
 cmp w14,w13
 b.eq 4f
 cmp w14,w11
 b.ne 2f
 str x9,[sp,#-16]!
 b 3f
2:
 cmp w14,w12
 b.ne 3f
 mov x17,sp
 cmp x28,x17
 b.eq error
 ldr x10,[sp],#16
 sub x14,x10,x27
 lsr x14,x14,#1
 add x16,x9,#16
 str x16,[x22,x14]
 sub x14,x9,x27
 lsr x14,x14,#1
 add x16,x10,#16
 str x16,[x22,x14]
3:
 add x9,x9,#16
 b 1b
4:
 mov x17,sp
 cmp x28,x17
 b.ne error
 b code_start
.org 0x600
exit_ok:
 ldr x0,[x29,#16]
 cbz x0,1f
 ldr x0,[x29,#24]
 movz x9,#0x1600
 movk x9,#8,lsl#16
 cmp x0,x9
 b.ne error
 bl flush
1:
 mov x0,#0
 mov x8,#93
 svc #0
 brk #0
.org 0x640
exit_bad:
 b failure
.org 0x680
choose_files:
 mov x28,x30
 mov x1,#12288
 bl alloc
 mov x29,x0
 mov w9,#1
 str w9,[x29,#8]
 ldr x9,[sp]
 cmp x9,#1
 b.eq 3f
 add x23,sp,#16
 mov w24,#3
 cmp x9,#3
 b.eq 2f
 cmp x9,#4
 b.ne failure
 ldr x18,[x23]
 adr x17,win64
 bl same
 mov w24,#1
 cbnz w0,1f
 adr x17,x64
 bl same
 mov w24,#2
 cbnz w0,1f
 adr x17,arm64
 bl same
 mov w24,#3
 cbnz w0,1f
 adr x17,rv64
 bl same
 mov w24,#4
 cbz w0,failure
1:
 add x23,x23,#8
2:
 ldr x1,[x23]
 mov x0,#-100
 mov x2,#0
 mov x3,#0
 mov x8,#56
 svc #0
 tbnz x0,#63,failure
 str w0,[x29]
 ldr x1,[x23,#8]
 mov x0,#-100
 mov x2,#193
 mov x3,#0x1ed
 mov x8,#56
 svc #0
 tbnz x0,#63,failure
 str w0,[x29,#8]
 ldr x9,[x23,#8]
 str x9,[x29,#16]
 strb w24,[x29,#32]
3:
 mov x30,x28
 ret
same:
 mov x14,x18
1:
 ldrb w9,[x14],#1
 ldrb w10,[x17],#1
 cmp w9,w10
 b.ne 2f
 cbnz w9,1b
 mov w0,#1
 ret
2:
 mov w0,#0
 ret
failure:
 cbz x29,1f
 ldr x1,[x29,#16]
 cbz x1,1f
 mov x0,#-100
 mov x2,#0
 mov x8,#35
 svc #0
1:
 mov x0,#2
 adr x1,hint
 mov x2,#hint_end-hint
 mov x8,#64
 svc #0
 mov x0,#2
 mov x8,#93
 svc #0
 brk #0
win64: .asciz "win64"
x64: .asciz "linux-x64"
arm64: .asciz "linux-arm64"
rv64: .asciz "linux-riscv64"
hint: .ascii "usage: cao [win64|linux-x64|linux-arm64|linux-riscv64] source.cao new-output\n"
hint_end:
// File-mode buffers. Raw stdin/stdout are still unbuffered.
.org 0x1000
buf_input:
 ldrb w9,[x29,#32]
 cbz w9,1f
 strb wzr,[x29,#32]
 strb w9,[x19]
 ret
1:
 ldr x9,[x29,#16]
 cbnz x9,2f
 ldr w0,[x29]
 mov x1,x19
 mov x2,#1
 mov x8,#63
 svc #0
 ret
2:
 add x12,x29,#4096
 ldr w9,[x29,#40]
 ldr w10,[x29,#44]
 cmp w9,w10
 b.lo 3f
 ldr w0,[x29]
 mov x1,x12
 mov x2,#4096
 mov x8,#63
 svc #0
 tbnz x0,#63,error
 cbz x0,4f
 str w0,[x29,#44]
 mov w9,#0
3:
 ldrb w10,[x12,x9]
 cbz w10,error
 strb w10,[x19]
 add w9,w9,#1
 str w9,[x29,#40]
4:
 ret
buf_output:
 ldr x9,[x29,#16]
 cbnz x9,1f
 ldr w0,[x29,#8]
 mov x1,x19
 mov x2,#1
 mov x8,#64
 svc #0
 cmp x0,#1
 b.ne error
 ret
1:
 ldr w9,[x29,#48]
 add x10,x29,#8192
 ldrb w11,[x19]
 strb w11,[x10,x9]
 add w9,w9,#1
 str w9,[x29,#48]
 ldr x10,[x29,#24]
 add x10,x10,#1
 str x10,[x29,#24]
 cmp w9,#4096
 b.ne 2f
 mov x13,x30
 bl flush
 mov x30,x13
2:
 ret
flush:
 ldr w2,[x29,#48]
 cbz w2,1f
 ldr w0,[x29,#8]
 add x1,x29,#8192
 mov x8,#64
 svc #0
 cmp x0,x2
 b.ne error
 str wzr,[x29,#48]
1:
 ret
.org 0x1500
code_start:
