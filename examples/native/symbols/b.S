.section .text.beta,"ax"
.byte 0x90,0x90,0x90
.globl beta_helper
.type beta_helper,@function
beta_helper:
jmp alpha_helper
.size beta_helper,.-beta_helper
