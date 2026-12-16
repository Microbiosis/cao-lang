.section .text.reply,"ax"
.byte 0x90,0x90,0x90
.globl make_reply
.type make_reply,@function
make_reply:
    call reply_length
    lea .Lmsg(%rip),%rsi
    ret
.size make_reply,.-make_reply
.Lmsg:
    .ascii "cao rel32 executed OK!\n"
