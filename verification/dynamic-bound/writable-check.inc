// SPDX-License-Identifier: MIT
// Write both independent data sections and check their relation every call.
    mov mutable_initial(%rip),%r11d
    sub mutable_zero(%rip),%r11d
    cmp $7,%r11d
    jne .bad_data
    incl mutable_initial(%rip)
    incl mutable_zero(%rip)
