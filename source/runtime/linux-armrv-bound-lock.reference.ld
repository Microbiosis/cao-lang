ENTRY(_start)
SECTIONS { . = 0x402000; .text : { *(.text.entry) *(.text*) *(.rodata*) } /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.riscv.attributes) } }
