.section .text.start,"ax"
.globl _start
.type _start,@function
_start:
    call make_reply
    mov $1, %eax
    mov $1, %edi
    syscall
    mov $60, %eax
    xor %edi,%edi
    syscall
.size _start,.-_start
.section .text.length,"ax"
.globl reply_length
.type reply_length,@function
reply_length:
    mov $23,%edx
    ret
.size reply_length,.-reply_length
