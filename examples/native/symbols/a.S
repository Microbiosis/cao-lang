.section .text.alpha,"ax"
.byte 0x90,0x90
.globl alpha_helper
.type alpha_helper,@function
alpha_helper:
call beta_helper
ret
.size alpha_helper,.-alpha_helper
