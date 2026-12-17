.text
.globl _start
.type _start,%function
_start:
  adr x3, call_delta
  ldrsw x4, [x3]
  add x4, x3, x4
  mov x0, #19
  blr x4
  mov x8, #93
  svc #0
.size _start,.-_start
.p2align 2
call_delta:
.reloc call_delta, R_AARCH64_PREL32, provider
.word 0
.globl provider
.type provider,%function
provider:
  add x0, x0, #23
  ret
.size provider,.-provider
